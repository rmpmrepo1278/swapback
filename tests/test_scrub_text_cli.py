import json, os, subprocess, sys
def run(args, cfg, inp=None):
    env=dict(os.environ, SWAPBACK_CONFIG=str(cfg))
    return subprocess.run([sys.executable,"-B","-c","import sys; from swapback.core import main; main()",*args],env=env,input=inp,capture_output=True,text=True,timeout=30)
def cfg(tmp_path):
    known=tmp_path/"known.yaml"; known.write_text("PERSON:\n  - Zorblat Quenneville\nEMAIL:\n  - zorblat@example.org\n")
    c=tmp_path/"swapback.yaml"; c.write_text("mode: \"on\"\nknown_file: %s\nstate_dir: %s\n"%(known,tmp_path/"st"))
    return c
def test_scrub_text_stdin(tmp_path):
    r=run(["scrub-text","-"],cfg(tmp_path),"Mail Zorblat Quenneville at zorblat@example.org today\n")
    assert r.returncode==0, r.stderr
    assert "Zorblat" not in r.stdout and "zorblat@example" not in r.stdout
    assert "PERSON" in r.stdout
    assert json.loads(r.stderr)["counts"]
def test_scrub_text_file_out(tmp_path):
    src=tmp_path/"in.txt"; src.write_text("Zorblat Quenneville called\n")
    out=tmp_path/"out.txt"
    r=run(["scrub-text",str(src),"--out",str(out)],cfg(tmp_path))
    assert r.returncode==0, r.stderr
    assert "Zorblat" not in out.read_text()
