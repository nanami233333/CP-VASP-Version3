#!/usr/bin/env python3
"""
Static Interface, Module Dependency & C-Preprocessor Verifier for
CP-VASP Version 3 (VASP 6.6.1 + VASPsol + CP-VASP v2/v1).

Usage:
    python verify_vasp661_patch.py /path/to/vasp.6.6.1/src [--run-cpp] [--wsl-cpp] [--vaspsol-only]
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def strip_fortran_comment(line: str) -> str:
    in_sq = False
    in_dq = False
    for idx, ch in enumerate(line):
        if ch == "'" and not in_dq:
            in_sq = not in_sq
        elif ch == '"' and not in_sq:
            in_dq = not in_dq
        elif ch == "!" and not in_sq and not in_dq:
            return line[:idx]
    return line


def join_continuations(text: str) -> list[str]:
    logical: list[str] = []
    buf = ""
    for raw in text.splitlines():
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        code = strip_fortran_comment(raw).rstrip()
        if not code.strip():
            continue
        stripped = code.lstrip()
        if stripped.startswith("&"):
            stripped = stripped[1:].lstrip()
        if buf:
            buf += " " + stripped
        else:
            buf = stripped
        if buf.endswith("&"):
            buf = buf[:-1].rstrip()
        else:
            logical.append(buf)
            buf = ""
    if buf:
        logical.append(buf)
    return logical


def split_top_level_args(arg_str: str) -> list[str]:
    args: list[str] = []
    depth = 0
    cur: list[str] = []
    in_sq = False
    in_dq = False
    for ch in arg_str:
        if ch == "'" and not in_dq:
            in_sq = not in_sq
            cur.append(ch)
        elif ch == '"' and not in_sq:
            in_dq = not in_dq
            cur.append(ch)
        elif not in_sq and not in_dq:
            if ch == "(":
                depth += 1
                cur.append(ch)
            elif ch == ")":
                depth -= 1
                cur.append(ch)
            elif ch == "," and depth == 0:
                args.append("".join(cur).strip())
                cur = []
            else:
                cur.append(ch)
        else:
            cur.append(ch)
    tail = "".join(cur).strip()
    if tail:
        args.append(tail)
    return args


def extract_paren_call(stmt: str, prefix_regex: str) -> list[str] | None:
    m = re.search(prefix_regex, stmt, flags=re.IGNORECASE)
    if not m:
        return None
    i = m.end()
    while i < len(stmt) and stmt[i].isspace():
        i += 1
    if i >= len(stmt) or stmt[i] != "(":
        return []
    depth = 0
    start = i + 1
    in_sq = False
    in_dq = False
    for j in range(i, len(stmt)):
        ch = stmt[j]
        if ch == "'" and not in_dq:
            in_sq = not in_sq
        elif ch == '"' and not in_sq:
            in_dq = not in_dq
        elif not in_sq and not in_dq:
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    return split_top_level_args(stmt[start:j])
    raise AssertionError(f"Unclosed parenthesis in statement: {stmt[:120]}")


def parse_objects_order(objects_path: Path) -> list[str]:
    text = objects_path.read_text(encoding="utf-8", errors="replace")
    objs: list[str] = []
    in_source = False
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("#"):
            continue
        if s.startswith("SOURCE="):
            in_source = True
            s = s[len("SOURCE=") :]
        elif in_source and re.match(r"^[A-Z0-9_]+\s*=", s):
            break
        if in_source:
            for tok in s.replace("\\", " ").split():
                if tok.endswith(".o"):
                    objs.append(tok)
    return objs


def verify_objects(src_dir: Path) -> None:
    objs = parse_objects_order(src_dir / ".objects")
    assert "solvation.o" in objs, "solvation.o missing from SOURCE in .objects"
    solv_i = objs.index("solvation.o")

    must_precede = ["c2f_interface.o", "tutor.o", "mpi.o", "incar_reader.o", "reader_base.o"]
    for dep in must_precede:
        assert dep in objs, f"{dep} missing from SOURCE in .objects"
        dep_i = objs.index(dep)
        assert dep_i < solv_i, f"Dependency order violation: {dep} ({dep_i}) must precede solvation.o ({solv_i})"

    must_follow = [
        "pot.o",
        "electron.o",
        "electron_all.o",
        "electron_lhf.o",
        "electron_OEP.o",
        "force.o",
        "rot.o",
        "subrot_scf.o",
        "linear_response.o",
        "elinear_response.o",
        "ilinear_response.o",
    ]
    for consumer in must_follow:
        if consumer in objs:
            con_i = objs.index(consumer)
            assert solv_i < con_i, f"Dependency order violation: solvation.o ({solv_i}) must precede {consumer} ({con_i})"
    print(f"[OK] .objects dependency order verified (solvation.o index={solv_i} < pot.o index={objs.index('pot.o')}).")


def verify_raw_sources(src_dir: Path, vaspsol_only: bool) -> None:
    rejs = list(src_dir.glob("*.rej"))
    assert not rejs, f"Found unexpected .rej files: {rejs}"

    solv = (src_dir / "solvation.F").read_text(encoding="utf-8", errors="replace")
    pot = (src_dir / "pot.F").read_text(encoding="utf-8", errors="replace")
    mpi = (src_dir / "mpi.F").read_text(encoding="utf-8", errors="replace")
    reader = (src_dir / "reader.F").read_text(encoding="utf-8", errors="replace")
    main = (src_dir / "main.F").read_text(encoding="utf-8", errors="replace")

    assert "MODULE POT_LPCM_K" in solv
    assert "MODULE POT_K" in solv
    assert "MODULE solvation" in solv
    for forbidden in ["M_sum_s(", "CALL RDATAB(", "FILE='INCAR'"]:
        for line in solv.splitlines():
            code = strip_fortran_comment(line)
            assert forbidden not in code, f"Legacy construct '{forbidden}' still active in solvation.F: {line}"
    assert "USE reader_tags" in solv
    assert "FERMISHIFT" in solv

    assert "SUBROUTINE M_sum_1(COMM, v1)" in mpi

    fermishift_pos = pot.index("CALL GET_FERMISHIFT(LATT_CUR, T_INFO, GRIDC, WDES, CWORK, CHTOT)")
    clobber_pos = pot.index("CALL RL_ADD(TOTAL_CHARGE_DENSITY, 1.0_q, TOTAL_CHARGE_DENSITY, 0.0_q, CWORK, GRIDC)")
    pot_flip_pos = pot.index("CALL POT_FLIP(CVTOT, GRIDC,WDES%NCDIJ )")
    assert fermishift_pos < clobber_pos < pot_flip_pos, (
        "CRITICAL: GET_FERMISHIFT in pot.F must execute BEFORE #ifdef PLUGINS overwrites CWORK!"
    )
    assert "OFFLOAD_ON_PUSH(.FALSE.)" in pot

    if not vaspsol_only:
        assert "FSOLV_CORR" in solv
        assert "OPTIONAL :: plusorminus" in solv
        expected_tags = [
            "TARGETMU",
            "INIT_ECHANGE",
            "ECHANGE_MAX",
            "CAP_MAX",
            "FERMICONVERGE",
            "LCEP",
            "LSOLOFF",
            "NEADJUST",
            "NESCHEME",
            "MNE",
            "MN",
            "VNE",
            "PN",
            "T_ETA",
            "M_ETA",
            "ETA_LENGTH",
        ]
        for tag in expected_tags:
            assert f"'{tag}'" in reader, f"INCAR tag '{tag}' missing from PROCESS_INCAR in reader.F"
        assert "USE POT_K, ONLY: FERMISHIFT, FSOLV_CORR" in main
        assert "CNNE = SUM(T_INFO%NITYP(1:T_INFO%NTYP)*P(1:T_INFO%NTYP)%ZVALF*T_INFO%VCA(1:T_INFO%NTYP))" in main

    print("[OK] Raw source audit passed (no legacy RDATAB/M_sum_s, GET_FERMISHIFT precedes PLUGINS CWORK overwrite, GPU offload sync present).")


def to_wsl_path(win_path: Path) -> str:
    s = str(win_path.resolve()).replace("\\", "/")
    if len(s) >= 2 and s[1] == ":":
        drive = s[0].lower()
        return f"/mnt/{drive}{s[2:]}"
    return s


def run_cpp_file(src_dir: Path, filename: str, cpp_flags: list[str], use_wsl: bool) -> str:
    with tempfile.NamedTemporaryFile(suffix=".f90", delete=False) as tmp:
        out_path = Path(tmp.name)
    try:
        if use_wsl:
            wsl_src = to_wsl_path(src_dir)
            wsl_in = to_wsl_path(src_dir / filename)
            wsl_out = to_wsl_path(out_path)
            flag_str = " ".join(cpp_flags)
            cmd = [
                "wsl",
                "sh",
                "-c",
                f'gcc -E -x assembler-with-cpp -C -w -I"{wsl_src}" {flag_str} "{wsl_in}" > "{wsl_out}"',
            ]
        else:
            cmd = [
                "gcc",
                "-E",
                "-x",
                "assembler-with-cpp",
                "-C",
                "-w",
                f"-I{src_dir}",
                *cpp_flags,
                str(src_dir / filename),
                "-o",
                str(out_path),
            ]
        res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if res.returncode != 0:
            raise RuntimeError(f"CPP failed on {filename} ({cpp_flags}):\n{res.stderr}\n{res.stdout}")
        return out_path.read_text(encoding="utf-8", errors="replace")
    finally:
        out_path.unlink(missing_ok=True)


def check_block_balance_and_macros(filename: str, f90_text: str, config_name: str, vaspsol_only: bool) -> None:
    unexpanded = ["GPACC", "GPOMP", "__GPU", "__CPU", "CALLMPI(", "io_begin", "io_end"]
    push_cnt = 0
    pop_cnt = 0
    if_depth = 0
    do_depth = 0

    stmts = join_continuations(f90_text)
    labels_defined: set[str] = set()
    for raw in f90_text.splitlines():
        code = strip_fortran_comment(raw)
        m_lbl = re.match(r"^\s*(\d+)\s+\bFORMAT\b", code, flags=re.IGNORECASE)
        if m_lbl:
            labels_defined.add(m_lbl.group(1))

    for stmt in stmts:
        for macro in unexpanded:
            assert not stmt.startswith(macro) and f" {macro}" not in stmt, (
                f"[{config_name}] Unexpanded macro '{macro}' in {filename}: {stmt}"
            )
        u = stmt.upper()
        if "CALL OFFLOAD_ON_PUSH(" in u:
            push_cnt += 1
        if re.search(r"\bCALL\s+OFFLOAD_ON_POP\b", u):
            pop_cnt += 1

        u_nolbl = re.sub(r"^\d+\s+", "", u).strip()
        u_noname = re.sub(r"^[A-Z_][A-Z0-9_]*\s*:\s*", "", u_nolbl)

        if re.match(r"^IF\s*\(.*\)\s*THEN$", u_noname):
            if_depth += 1
        elif re.match(r"^END\s*IF(\s+[A-Z_][A-Z0-9_]*)?$", u_noname):
            if_depth -= 1
            assert if_depth >= 0, f"[{config_name}] Unmatched ENDIF in {filename}: {stmt}"

        if re.match(r"^DO(\b|\s|$)", u_noname) and not re.match(r"^DO\s+\d+\b", u_noname):
            do_depth += 1
        elif re.match(r"^END\s*DO(\s+[A-Z_][A-Z0-9_]*)?$", u_noname):
            do_depth -= 1
            assert do_depth >= 0, f"[{config_name}] Unmatched ENDDO in {filename}: {stmt}"

    assert if_depth == 0, f"[{config_name}] Unbalanced IF/ENDIF depth={if_depth} in {filename}"
    assert do_depth == 0, f"[{config_name}] Unbalanced DO/ENDDO depth={do_depth} in {filename}"
    assert push_cnt == pop_cnt, f"[{config_name}] Unbalanced OFFLOAD_ON_PUSH ({push_cnt}) vs POP ({pop_cnt}) in {filename}"

    if filename == "main.F" and not vaspsol_only:
        for req_lbl in ("2981", "1111", "1112"):
            assert req_lbl in labels_defined, f"[{config_name}] Missing FORMAT label {req_lbl} in main.F"


def check_cross_file_interfaces(f90_map: dict[str, str], config_name: str, vaspsol_only: bool) -> None:
    main_stmts = join_continuations(f90_map["main.F"])
    reader_stmts = join_continuations(f90_map["reader.F"])
    pot_stmts = join_continuations(f90_map["pot.F"])
    solv_stmts = join_continuations(f90_map["solvation.F"])

    call_reader_args = None
    for s in main_stmts:
        res = extract_paren_call(s, r"^\s*CALL\s+READER\b")
        if res is not None:
            call_reader_args = res
            break
    sub_reader_args = None
    for s in reader_stmts:
        res = extract_paren_call(s, r"^\s*SUBROUTINE\s+READER\b")
        if res is not None:
            sub_reader_args = res
            break

    assert call_reader_args is not None and sub_reader_args is not None
    assert len(call_reader_args) == len(sub_reader_args), (
        f"[{config_name}] READER argument count mismatch: main.F passes {len(call_reader_args)}, "
        f"reader.F expects {len(sub_reader_args)}"
    )
    if not vaspsol_only:
        expected_cpm_tail = [
            "TARGETMU",
            "INIT_ECHANGE",
            "ECHANGE_MAX",
            "CAP_MAX",
            "NEADJUST",
            "NESCHEME",
            "FERMICONVERGE",
            "LCEP",
            "LSOLOFF",
            "VNE",
            "MNE",
            "T_ETA",
            "M_ETA",
            "ETA_LENGTH",
        ]
        assert [a.upper() for a in call_reader_args[-14:]] == expected_cpm_tail
        assert [a.upper() for a in sub_reader_args[-14:]] == expected_cpm_tail

    for fname, stmts in [("pot.F", pot_stmts), ("main.F", main_stmts)]:
        for s in stmts:
            args = extract_paren_call(s, r"\bCALL\s+SOL_VCORRECTION\b")
            if args is not None:
                assert len(args) in (8, 9), f"[{config_name}] Invalid SOL_VCORRECTION arg count {len(args)} in {fname}: {s}"

    gf_calls = [extract_paren_call(s, r"\bCALL\s+GET_FERMISHIFT\b") for s in pot_stmts]
    gf_calls = [c for c in gf_calls if c is not None]
    assert len(gf_calls) == 1 and len(gf_calls[0]) == 6, f"[{config_name}] Invalid GET_FERMISHIFT call in pot.F: {gf_calls}"

    has_c2f_errfc = any(re.search(r"^USE\s+C2F_INTERFACE\s*,\s*ONLY\s*:\s*ERRFC\b", s, re.I) for s in solv_stmts)
    assert has_c2f_errfc, f"[{config_name}] ERRFC not bound via USE c2f_interface in solvation.F!"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("vasp_src", type=Path, help="Path to patched VASP 6.6.1 src/ directory")
    ap.add_argument("--run-cpp", action="store_true", help="Run gcc -E C-preprocessor verification")
    ap.add_argument("--wsl-cpp", action="store_true", help="Invoke gcc inside WSL")
    ap.add_argument("--vaspsol-only", action="store_true", help="Verify standalone VASPsol without CP-VASP")
    args = ap.parse_args()

    src_dir = args.vasp_src
    if (src_dir / "src" / "main.F").exists():
        src_dir = src_dir / "src"

    verify_objects(src_dir)
    verify_raw_sources(src_dir, vaspsol_only=args.vaspsol_only)

    if args.run_cpp or args.wsl_cpp:
        use_wsl = args.wsl_cpp or (os.name == "nt" and shutil.which("gcc") is None)
        configs = {
            "std": ["-DMPI", "-Dvasp6", "-Dtbdyn", "-Dfock_dblbuf", "-DNGZhalf"],
            "gam": ["-DMPI", "-Dvasp6", "-Dtbdyn", "-Dfock_dblbuf", "-DNGZhalf", "-DwNGZhalf"],
            "ncl_full": [
                "-DMPI",
                "-Dvasp6",
                "-Dtbdyn",
                "-Dfock_dblbuf",
                "-Dsol_compat",
                "-DVASP_HDF5",
                "-Dlibbeef",
                "-DPLUGINS",
                "-DVASP_DEBUG",
            ],
            "acc_offload": ["-DMPI", "-Dvasp6", "-Dtbdyn", "-DNGZhalf", "-DACC_OFFLOAD", "-DOFFLOADING"],
            "omp_offload": ["-DMPI", "-Dvasp6", "-Dtbdyn", "-DNGZhalf", "-DOMP_OFFLOAD", "-DOFFLOADING"],
            "serial": ["-Dvasp6", "-Dtbdyn", "-DNGXhalf"],
        }
        target_files = ["solvation.F", "mpi.F", "pot.F", "reader.F", "main.F"]
        for cfg_name, flags in configs.items():
            f90_map: dict[str, str] = {}
            for fn in target_files:
                f90 = run_cpp_file(src_dir, fn, flags, use_wsl=use_wsl)
                check_block_balance_and_macros(fn, f90, cfg_name, vaspsol_only=args.vaspsol_only)
                f90_map[fn] = f90
            check_cross_file_interfaces(f90_map, cfg_name, vaspsol_only=args.vaspsol_only)
            print(
                f"[OK] CPP + AST/interface verification passed for '{cfg_name}' "
                f"({' '.join(flags)}) across {', '.join(target_files)}."
            )

    print("\nALL VERSION 3 (VASP 6.6.1 + VASPsol + CP-VASP) VERIFICATION CHECKS PASSED.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
