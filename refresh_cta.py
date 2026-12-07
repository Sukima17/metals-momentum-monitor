"""Refresh the independent local research preview using code, without credentials or an LLM."""
import argparse
import subprocess
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parent

def run(script,*args):
    return subprocess.run([sys.executable,str(ROOT/script),*args],cwd=ROOT).returncode

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline",action="store_true",help="Use last validated input snapshots")
    parser.add_argument("--kpler-dir",type=Path,help="Optional local folder containing new private report PDFs")
    parser.add_argument("--ocr-dir",type=Path,help="English Tesseract language bundle for the local PDF reader")
    args=parser.parse_args()
    report_dir=args.kpler_dir or ROOT/"kpler-inbox"
    if args.kpler_dir or report_dir.is_dir():
        extra=["--ocr-dir",str(args.ocr_dir)] if args.ocr_dir else []
        if run("tools/import_cta_reports.py",str(report_dir),*extra):
            sys.exit("Report import failed; existing preview retained.")
    weekly_ok=True
    if not args.offline:
        weekly_ok=run("cta_weekly.py")==0
        if not weekly_ok:
            print("Weekly update failed. Rebuilding prices with last validated weekly vintage.",file=sys.stderr)
    code=run("cta_preview.py",*(["--offline"] if args.offline else []))
    if code==0:
        code=run("style_dashboard.py",*(["--offline"] if args.offline else []))
    if code==0:
        print("Preview:",ROOT/"dist"/"cta.html")
    sys.exit(code or (0 if weekly_ok else 2))
