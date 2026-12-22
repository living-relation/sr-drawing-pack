"""Who may use the drawing editor (ADR-128, Daniel's X1a): only sparkCAD Engineers edit, save or send to the vault.

The editor asks for the platform sign-in (the same email and password as Save to vault) and asks the server what the
user may do; the client never decides the level. Engineer: everything. Anyone else (Read-only or no sparkCAD access)
gets nothing from the drawing: only a message that the editor is for Engineers and a link to sparkCAD, where Read-only
users view and download released drawings (Daniel 2026-12-12, compliance; ADR-130 replaces the view-only mode).

The password is typed once (ADR-212, Daniel 2026-12-22): this PC remembers an Engineer's sign-in for its Windows user
(srdp_lifecycle/kept_sign_in.py; never the password), shared by Fusion and every editor window, until Sign out or
until the platform no longer accepts it. Each time the editor opens, the server is asked again what the user may do.

The vault refuses non-Engineers on every call by itself (IAP scad__engineer); this gate is the second lock.
"""
import time

ENGINEER, READONLY, NONE = 'engineer', 'readonly', 'none'
SIGNED_OUT, UNSET = 'signed_out', 'unset'
LABELS = {ENGINEER: 'Engineer', READONLY: 'Read-only', NONE: 'No sparkCAD access'}
MESSAGES = {
    UNSET: 'This PC is not connected to sparkCAD yet (the file vault.json is missing from the SR Drawing settings '
           'folder). Ask the platform admin for it.',
    SIGNED_OUT: 'Sign in with your sparkCAD email and password. Only sparkCAD Engineers can edit drawings.',
    NONE: 'This login has no sparkCAD access, so the drawing cannot be shown. Ask a sparkCAD Engineer for access, '
          'or sign in with another login.',
    READONLY: 'The drawing editor is for sparkCAD Engineers. View and download drawings in sparkCAD.',
}


class AccessError(ValueError):
    """A command the signed-in user may not run, or no sign-in. The page shows the sign-in card again."""


class Access(object):
    def __init__(self, make_client, clock=time.time, problem=''):
        """make_client() -> a new vault client (HttpVault), or None when this PC has no online vault set up; `problem`
        then says why and what to do (vault_client.setup_problem)."""
        self.make_client = make_client
        self.clock = clock
        self.client = None
        self.level = SIGNED_OUT
        self.email = ''
        self.signed_in_at = None
        self.name = ''
        self.note = ''
        first = make_client()
        self.unset = first is None
        if self.unset:
            self.note = problem
        store = getattr(first, 'store', None)
        self.remembers = store is not None and store.usable()
        self.sparkcad_url = (getattr(first, 'base_url', '') or '').rstrip('/') + '/spark_cad/' if first else ''

    # ---- signing in ----
    def sign_in(self, email, password):
        """Sign in with the platform login and ask the server for the level. Raises AccessError when refused."""
        from srdp_lifecycle import vault_client
        if self.unset:
            raise AccessError(self.note or MESSAGES[UNSET])
        if not (email or '').strip() or not password:
            raise AccessError('Type your sparkCAD email and password.')
        client = self.make_client()
        try:
            client.login(email, password)
            level = client.access()
        except vault_client.VaultError as e:
            raise AccessError('Not signed in: %s' % e)
        if level == ENGINEER:
            client.remember()                # nobody else's sign-in is kept (ADR-132, ADR-212)
        self._take(client, level, (client.user_info or {}).get('email') or email.strip(), self.clock())
        return self.state()

    def resume(self):
        """Take up the sign-in this PC remembers (ADR-212), without a password. The server still decides the level,
        every time. A sign-in the server no longer accepts, or one that is no longer an Engineer's, is forgotten on
        this PC. When sparkCAD cannot be reached the sign-in stays kept and the editor stays closed until it can."""
        from srdp_lifecycle import vault_client
        if self.unset or self.level == ENGINEER:
            return self.state()
        client = self.make_client()
        if not client.resume():
            return self.state()
        email = client.email
        try:
            level = client.access()
        except vault_client.VaultError as e:
            if client.session is not None:          # no answer: nothing is forgotten
                self.note = 'Your sign-in could not be checked (%s). Try again, or sign in here.' % e
            return self.state()
        if level != ENGINEER:
            client.forget()
        self._take(client, level, (client.user_info or {}).get('email') or email, client.signed_in_at or self.clock())
        return self.state()

    def sign_out(self):
        """Sign out on this PC, for Fusion and every editor window (ADR-212). The user's sparkCAD in a browser, and
        their sign-in on another PC, stay as they are."""
        if self.client is not None:
            self.client.forget(tell_server=True)
        self._sign_out('You are signed out on this PC. Your changes are kept.')
        return self.state()

    def _take(self, client, level, email, at):
        if level != ENGINEER:
            client = None            # only an Engineer's token is kept; nobody else gets anything here (ADR-130)
        self.client, self.level, self.email, self.signed_in_at, self.note = client, level, email, at, ''
        self.name = client.full_name() if client is not None and hasattr(client, 'full_name') else ''

    def _sign_out(self, note):
        self.client, self.level, self.email, self.signed_in_at, self.note = None, SIGNED_OUT, '', None, note
        self.name = ''

    # ---- what is allowed ----
    def current(self):
        """The level now. A sign-in that was signed out in another SR Tools window is over here too."""
        if self.unset:
            return UNSET
        if self.client is not None and not self.client.live():
            self._sign_out('Sign in again; your changes are kept.')
        return self.level

    def can_view(self):
        """Only an Engineer sees the drawing (ADR-130): Read-only users view drawings in sparkCAD."""
        return self.current() == ENGINEER

    def can_edit(self):
        return self.current() == ENGINEER

    def check(self, command):
        """Raise AccessError unless `command` is allowed now."""
        if command == 'sign_in':
            return
        level = self.current()
        if level == ENGINEER:
            return
        raise AccessError(self.note or MESSAGES[level])

    def vault_client(self):
        """The signed-in Engineer's vault client, for Save to vault and Open from vault."""
        self.check('save_to_vault')
        return self.client

    def lost_session(self):
        """The vault said the session is gone: sign out so the page asks for the password again."""
        self._sign_out('The vault asked you to sign in again; your changes are kept.')

    def state(self):
        """What the page shows: the level, who, and the message for the sign-in card or banner. remembers: this PC
        keeps an Engineer's sign-in, so the password is typed once."""
        level = self.current()
        out = {'level': level, 'label': LABELS.get(level, ''), 'email': self.email,
               'can_view': level == ENGINEER, 'can_edit': level == ENGINEER,
               'can_sign_in': level != UNSET, 'remembers': self.remembers,
               'message': self.note or MESSAGES.get(level, '')}
        if level in (READONLY, NONE) and self.sparkcad_url:
            out['sparkcad_url'] = self.sparkcad_url
        return out


def from_settings():
    """The gate for this PC: the online vault from vault.json."""
    from sr_fusion_common import settings
    from srdp_lifecycle import vault_client

    def make_client():
        cfg = settings.load(vault_client.SETTINGS_NAME, vault_client.DEFAULTS)
        client = vault_client.from_settings(cfg, settings.settings_dir())
        return client if isinstance(client, vault_client.HttpVault) else None
    return Access(make_client, problem=vault_client.setup_problem(settings.settings_dir()))
