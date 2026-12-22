"""Who may change a vault model in Fusion (ADR-200, Daniel 2026-12-22): only the engineer who has it checked out in
sparkCAD, after starting a change there. Everyone else can look, measure, export and use Save As; the copy is free.

Plain Python: which Fusion commands count as a change or a save, what the vault's answer means, and the words shown. The
Fusion side is vault_lock.py. Fusion lets an add-in cancel a command before it runs, never the save event itself, so a
save is stopped as the command it is (tried in work Fusion 2026-12-22: Ctrl+S, the Save button and API saves all start
PLM360SaveCommand; dragging a part starts FusionDragComponentsCommand).
"""
import re
import time

SAVES = frozenset((
    'PLM360SaveCommand', 'SaveDocumentCommand', 'PLM360SaveAsLatestCommand', 'PLM360SaveAsLatestOnQATCommand',
    'SaveMigratedDocumentsCmd', 'SaveComputedStateCommand', 'SaveBOMDataCmd', 'CreateVersionCommand',
    'CreateVersionCommandFromCtxMenu', 'DashboardCreateMilestoneCommand', 'DisableReadOnlyCmd'))
SAVE_AS = 'PLM360SaveAsCommand'
# Toolbar panels whose buttons change the model, by the word in the panel's id. Asked from Fusion, so a new tool counts.
EDIT_PANEL = re.compile(r'Create|Modify|Assemble|Assembly|Construct|Insert|Configure|Snapshot|Primitive|Symmetry|Refold|'
                        r'Annotate|Relationship|Motion|Contact|PartsSetup|Prepare|TSplineUtil')
# Commands that are in no panel: the right-click menus, the timeline, dragging, and the Delete and paste keys.
EDIT_ID = re.compile(r'Delete|Drag|Rename|[Ss]uppress|Paste|^CutCommand$|Redo|Edit(?!InPlace|orSide)|Redefine|Dissolve|'
                     r'^Sketch(?!ShowHide)|^Constraint(?!d)|^Configure|DesignConfiguration|Spline|^Draw(?:CV|Rect|Circ|Poly|Arc|Slot)|FusionRoll|FusionTrim|FusionReorder|GroupFeature|'
                     r'(?:Sketch|Feature|Snapshot)Activate$|ActivateRow|BreakXRef|BreakExternal|BreakLink|'
                     r'GetLatest|GetAllLatest|UpdateAllLatest|AdvanceToLatest|RefreshDocument|UpdateXRef|^FusionGround|UnGround|^GroundTo|'
                     r'RigidSub|FlexibleSub|[Ll]ockJoint|RestoreJoint|JointAs|MakeIndependent|ConvertTo|ComponentReplace|ChangeConfig|'
                     r'AndReplace|ImportAndReplace|FusionImport|ChangeActiveUnits|ChangeParameter|UpdateParameter|'
                     r'PhysicalMaterial|^MaterialCommand$|^AppearanceCommand$|FusionMove|AlignComponents|AlignGeometry|'
                     r'NewCompCmd|SoftDelete|^(?:Surf)?(?:Box|Cylinder|Sphere|Torus|Coil)$|Decal|Canvas|^Fasteners(?!Options)|FlatPatternFrom|^srFastener')
LOOKS = re.compile(r'Export|^SaveSketchAs|Visibility|^RemoveNamedView|HalfSection|Analysis|^SketchInfo|^SketchGrid|'
                   r'^SketchSnap|SketchFindUnder|^PushDerive|^NewAssemblyFromPart|^MaterializedBomCmd|^FusionProperties|'
                   r'^Measure|FindIn|Expand|^FusionCollapse|Electron|^TSplineIsolate|^FusionDrawing|^FusionDoc|^Drawing|ShowInLocation|^srDrawing|'
                   r'^SaveAs|^FusionSaveAs(?!AndReplace)')


def kind(command, panels=()):
    """'save', 'edit' or '' (allowed) for a Fusion command. panels: the ids of the toolbar panels it is on."""
    if command in SAVES:
        return 'save'
    if LOOKS.search(command):
        return ''
    if EDIT_ID.search(command) or any(EDIT_PANEL.search(p) for p in panels):
        return 'edit'
    return ''


def is_free(state):
    """May this engineer change the model? An item sparkCAD does not have yet is free: there is nothing to check out."""
    return bool(state) and (not state.get('known') or bool(state.get('mine')))


def why(number, state, problem=''):
    """One or two sentences: where the item stands and what to do. problem: why sparkCAD could not be asked."""
    if state is None:
        return '%s is a vault part, and sparkCAD could not say who has it checked out. %s' % (number, problem)
    rev = ' Rev %s' % state['rev'] if state.get('rev') else ''
    if state.get('obsolete'):
        return '%s%s is obsolete in sparkCAD.' % (number, rev)
    if state.get('held_by'):
        return '%s%s is checked out by %s.' % (number, rev, state['held_by'])
    if state.get('change_open'):
        return '%s%s has an open change, but you do not have it checked out. Check it out in sparkCAD first.' % (number, rev)
    return '%s%s is %s. Start a change in sparkCAD, then check it out.' % (
        number, rev, 'released' if state.get('released') else 'not checked out')


def refusal(kind_, text):
    return '%s\n\n%s\n\nYou can still look, measure and export. To make a different part from it, use File > Save As.' % (
        'This was not saved.' if kind_ == 'save' else 'This model is locked, so nothing was changed.', text)


class States(object):
    """What sparkCAD last said about each part number. ask(number) -> its answer (HttpVault.checkout_state); an error means
    no answer, and then the last answer of this Fusion session counts: a lost connection does not lock the engineer who has
    the file checked out, and never opens a locked one."""

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.found = {}         # number: {'state', 'at', 'problem'}

    def take(self, number, state, problem=''):
        old = self.found.get(number) or {}
        self.found[number] = {'state': state if state is not None else old.get('state'), 'at': self.clock(),
                              'problem': problem}

    def get(self, number):
        entry = self.found.get(number) or {}
        return entry.get('state'), entry.get('problem') or ''

    def age(self, number):
        entry = self.found.get(number)
        return self.clock() - entry['at'] if entry else float('inf')

    def forget(self):
        """After a sign-in: another engineer's answers say nothing about this one."""
        self.found.clear()
