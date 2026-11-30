"""A tiny stand-in for Fusion's toolbar objects, for the placement tests."""


class _Coll:
    def __init__(self):
        self._items = []

    @property
    def count(self):
        return len(self._items)

    def item(self, i):
        return self._items[i]

    def itemById(self, id_):
        for it in self._items:
            if it.id == id_:
                return it
        return None


class Control:
    def __init__(self, parent, cmd_def):
        self.parent, self.id = parent, cmd_def.id
        self.isPromoted = False
        self.isPromotedByDefault = False

    def deleteMe(self):
        self.parent.controls._items.remove(self)


class Controls(_Coll):
    def __init__(self, panel):
        super().__init__()
        self.panel = panel

    def addCommand(self, cmd_def):
        c = Control(self.panel, cmd_def)
        self._items.append(c)
        return c


class Panel:
    def __init__(self, owner, id_, name):
        self.owner, self.id, self.name = owner, id_, name
        self.controls = Controls(self)

    def deleteMe(self):
        self.owner._items.remove(self)


class Panels(_Coll):
    def add(self, id_, name):
        p = Panel(self, id_, name)
        self._items.append(p)
        return p


class Tab:
    def __init__(self, owner, id_, name):
        self.owner, self.id, self.name = owner, id_, name
        self.toolbarPanels = Panels()

    def deleteMe(self):
        self.owner._items.remove(self)


class Tabs(_Coll):
    def add(self, id_, name):
        t = Tab(self, id_, name)
        self._items.append(t)
        return t


class Workspace:
    def __init__(self, id_):
        self.id = id_
        self.toolbarTabs = Tabs()
        self.toolbarPanels = Panels()   # built-in panels, by id


class _AllPanels:
    def __init__(self, ui):
        self.ui = ui

    def _all(self):
        out = []
        for ws in self.ui.workspaces._items:
            out += ws.toolbarPanels._items
            for t in ws.toolbarTabs._items:
                out += t.toolbarPanels._items
        return out

    @property
    def count(self):
        return len(self._all())

    def item(self, i):
        return self._all()[i]

    def itemById(self, id_):
        for p in self._all():
            if p.id == id_:
                return p
        return None


class CmdDef:
    def __init__(self, id_, name):
        self.id, self.name = id_, name


class UI:
    def __init__(self, builtin_panels=('SolidScriptsAddinsPanel', 'SolidMakePanel', 'InsertPanel')):
        self.workspaces = _Coll()
        ws = Workspace('FusionSolidEnvironment')
        for pid in builtin_panels:
            ws.toolbarPanels.add(pid, pid)
        self.workspaces._items.append(ws)
        self.allToolbarPanels = _AllPanels(self)

    @property
    def design(self):
        return self.workspaces.itemById('FusionSolidEnvironment')
