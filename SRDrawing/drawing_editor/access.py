"""Who may use the drawing editor (ADR-128, Daniel's X1a): only sparkCAD Engineers edit, save or send to the vault.

The editor asks for the platform sign-in (the same email and password as Save to vault) and asks the server what the
user may do; the client never decides the level. Engineer: everything. Anyone else (Read-only or no sparkCAD access)
gets nothing from the drawing: only a message that the editor is for Engineers and a link to sparkCAD, where Read-only
users view and download released drawings (Daniel 2026-12-12, compliance; ADR-130 replaces the view-only mode). The sign-in lives only in this process (never written to disk)
and lasts until the editor closes or `sign_in_hours` (vault.json, default 12) pass since the sign-in, whichever is
first. The Fusion add-in hands its own sign-in over when it opens the editor, so one sign-in covers both.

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
    def __init__(self, make_client, hours, clock=time.time, problem=''):
        """make_client() -> a new vault client (HttpVault), or None when this PC has no online vault set up; `problem`
        then says why and what to do (vault_client.setup_problem)."""
        self.make_client = make_client
        self.hours = float(hours)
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
        self._take(client, level, (client.user_info or {}).get('email') or email.strip(), self.clock())
        return self.state()

    def adopt(self, handed):
        """Take the sign-in the Fusion add-in handed over (vault_client.read_hand_over). The server still decides the
        level. A hand-over that is too old, or one the server does not accept, leaves the editor signed out."""
        from srdp_lifecycle import vault_client
        if self.unset or not handed:
            return self.state()
        at = float(handed['signed_in_at'])
        if self.clock() >= at + self.hours * 3600:
            return self.state()
        client = self.make_client()
        client.adopt(handed)
        try:
            level = client.access()
        except vault_client.VaultError as e:
            self.note = 'The sign-in from Fusion could not be checked (%s); sign in here.' % e
            return self.state()
        self._take(client, level, (client.user_info or {}).get('email') or handed.get('email') or '', at)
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
        """The level now: a sign-in past its time limit signs out."""
        if self.unset:
            return UNSET
        if self.signed_in_at is not None and self.clock() >= self.until():
            self._sign_out('Your sign-in ran out after %s hours. Sign in again; your changes are kept.'
                           % _hours_text(self.hours))
        return self.level

    def until(self):
        return (self.signed_in_at or 0) + self.hours * 3600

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
        """The signed-in Engineer's vault client, for Save to vault and Open from vault. The token handed over by
        Fusion is never renewed here (ADR-128); once it runs out the editor asks for the password again."""
        self.check('save_to_vault')
        if not self.client.live():
            self._sign_out('Sign in again to reach the vault (the sign-in from Fusion lasts an hour for vault '
                           'calls); your changes are kept.')
            raise AccessError(self.note)
        return self.client

    def lost_session(self):
        """The vault said the session is gone: sign out so the page asks for the password again."""
        self._sign_out('The vault asked you to sign in again; your changes are kept.')

    def state(self):
        """What the page shows: the level, who, until when, and the message for the sign-in card or banner."""
        level = self.current()
        out = {'level': level, 'label': LABELS.get(level, ''), 'email': self.email,
               'can_view': level == ENGINEER, 'can_edit': level == ENGINEER,
               'can_sign_in': level != UNSET, 'hours': self.hours,
               'message': self.note or MESSAGES.get(level, '')}
        if level in (READONLY, NONE) and self.sparkcad_url:
            out['sparkcad_url'] = self.sparkcad_url
        if self.signed_in_at is not None:
            out['until'] = time.strftime('%Y-%m-%d %H:%M', time.localtime(self.until()))
        return out


def _hours_text(hours):
    return ('%d' % hours) if float(hours).is_integer() else ('%g' % hours)


def from_settings():
    """The gate for this PC: the online vault from vault.json, the time limit from its sign_in_hours."""
    from sr_fusion_common import settings
    from srdp_lifecycle import vault_client

    def make_client():
        cfg = settings.load(vault_client.SETTINGS_NAME, vault_client.DEFAULTS)
        client = vault_client.from_settings(cfg, settings.settings_dir())
        return client if isinstance(client, vault_client.HttpVault) else None
    cfg = settings.load(vault_client.SETTINGS_NAME, vault_client.DEFAULTS)
    return Access(make_client, vault_client.sign_in_hours(cfg),
                  problem=vault_client.setup_problem(settings.settings_dir()))
