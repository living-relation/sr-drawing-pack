"""The AP242 copy of Fusion's AP214 STEP (ADR-076).

Fusion exports AP214 only. That file stays the item's fingerprinted STEP (ADR-060). Beside it this module writes
`<name>.ap242.step` with the engine's own STEP tools (OpenCascade through OCP), keeping the assembly tree, names and
colours. The hand-over records both files (docs/engine/handover-schema.md). The copy is made once per STEP, in the
background when SR Drawing builds the sheet, or at Save to vault if it is not there yet.

It needs OCP. A Python without it hands the copy to SR Drawing's own per-user Python (runtime_python, ADR-092);
while that is not set up yet, it starts the setup and says so, and the package has the AP214 STEP only.

    python SRDrawing/srdp_lifecycle/stepcopy.py MODEL.step     (writes MODEL.ap242.step)
"""
import os
import subprocess
import sys

SCHEMA = 'AP242DIS'   # OpenCascade's name for AP242 in write.step.schema
SUFFIX = '.ap242.step'
NO_TOOLS = 'the AP242 copy needs SR Drawing\'s own Python with OCP'
COPY_TIMEOUT_S = 900


class StepCopyError(Exception):
    """The AP242 copy could not be written; the message says why."""


def ap242_path(step):
    """'<folder>/<name>.ap242.step' beside the STEP."""
    return os.path.splitext(step)[0] + SUFFIX


def _has_ocp():
    try:
        import OCP.STEPCAFControl  # noqa: F401
    except ImportError:
        return False
    return True


def _runtime():
    """The add-in's runtime_python module (the add-in folder is on sys.path when SR Drawing runs)."""
    addin = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if addin not in sys.path:
        sys.path.insert(0, addin)
    import runtime_python
    return runtime_python


def _base_python():
    """A plain Python to start the setup with: this one when it is a Python, else none."""
    exe = sys.executable or ''
    name = os.path.basename(exe).lower()
    return exe if name.startswith('python') and os.path.isfile(exe) else None


def copy_elsewhere(step, out, run=subprocess.run, start_setup=None, env=None):
    """This Python has no OCP: write the copy with SRDRAWING_PYTHON or SR Drawing's own Python. While neither is
    there, start the setup in the background (once) and raise StepCopyError saying so."""
    rt = _runtime()
    env = os.environ if env is None else env
    base = rt.home(env)
    configured = env.get(rt.PYTHON_ENV, '')
    python = configured if configured and os.path.isfile(configured) else rt.ready_python(base)
    here = os.path.normcase(os.path.abspath(sys.executable or ''))
    if python and os.path.normcase(os.path.abspath(python)) != here:
        res = run([python, os.path.abspath(__file__), step], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                  timeout=COPY_TIMEOUT_S,
                  creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0) if os.name == 'nt' else 0)
        if res.returncode == 0 and os.path.isfile(out):
            return out
        text = res.stdout.decode('utf-8', 'replace') if isinstance(res.stdout, bytes) else (res.stdout or '')
        last = [ln.strip() for ln in text.splitlines() if ln.strip()][-1:] or ['exit code %s' % res.returncode]
        raise StepCopyError('%s; %s said: %s' % (NO_TOOLS, python, last[0]))
    if python:
        raise StepCopyError('%s; %s has no OCP' % (NO_TOOLS, python))
    starter = start_setup or rt.start_setup
    first = _base_python()
    started = starter(first, base) if first else None
    said = rt.status_message(base, started=started is not None)
    raise StepCopyError('%s. %s Save to vault again once it is ready.' % (NO_TOOLS, said))


def ensure_ap242(step, run=subprocess.run, start_setup=None, has_ocp=None):
    """The AP242 copy of `step`, written if it is missing or older than the STEP. Returns its path.
    Raises StepCopyError when it cannot be written; the AP214 STEP is never changed."""
    out = ap242_path(step)
    if os.path.isfile(out) and os.path.getmtime(out) >= os.path.getmtime(step):
        return out
    if not (has_ocp or _has_ocp)():
        return copy_elsewhere(step, out, run=run, start_setup=start_setup)
    try:
        from OCP.IFSelect import IFSelect_ReturnStatus
        from OCP.Interface import Interface_Static
        from OCP.STEPCAFControl import STEPCAFControl_Reader, STEPCAFControl_Writer
        from OCP.STEPControl import STEPControl_AsIs
        from OCP.TCollection import TCollection_ExtendedString
        from OCP.TDocStd import TDocStd_Document
        from OCP.XCAFApp import XCAFApp_Application
    except ImportError:
        raise StepCopyError(NO_TOOLS)
    app = XCAFApp_Application.GetApplication_s()
    doc = TDocStd_Document(TCollection_ExtendedString('XmlXCAF'))
    app.NewDocument(TCollection_ExtendedString('MDTV-XCAF'), doc)
    reader = STEPCAFControl_Reader()
    for mode in ('SetNameMode', 'SetColorMode', 'SetLayerMode'):
        getattr(reader, mode)(True)
    if reader.ReadFile(step) != IFSelect_ReturnStatus.IFSelect_RetDone or not reader.Transfer(doc):
        raise StepCopyError('the STEP could not be read for the AP242 copy')
    before = Interface_Static.CVal_s('write.step.schema')
    tmp = '%s.%d.tmp' % (out, os.getpid())
    try:
        Interface_Static.SetCVal_s('write.step.schema', SCHEMA)
        writer = STEPCAFControl_Writer()
        for mode in ('SetNameMode', 'SetColorMode', 'SetLayerMode'):
            getattr(writer, mode)(True)
        if not writer.Transfer(doc, STEPControl_AsIs) or writer.Write(tmp) != IFSelect_ReturnStatus.IFSelect_RetDone:
            raise StepCopyError('the AP242 copy could not be written')
    finally:
        Interface_Static.SetCVal_s('write.step.schema', before or '')
    from .handover import step_protocol
    if step_protocol(tmp) != 'AP242':
        os.remove(tmp)
        raise StepCopyError('the copy is not an AP242 file')
    os.replace(tmp, out)
    return out


def main(argv):
    if len(argv) != 2:
        print('usage: python stepcopy.py MODEL.step')
        return 2
    try:
        print(ensure_ap242(argv[1]))
    except StepCopyError as e:
        print('AP242 copy not written: %s' % e)
        return 1
    return 0


if __name__ == '__main__':
    _ADDIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if _ADDIN not in sys.path:
        sys.path.insert(0, _ADDIN)
    from srdp_lifecycle.stepcopy import main as _main  # noqa: E402  (relative imports need the package)
    sys.exit(_main(sys.argv))
