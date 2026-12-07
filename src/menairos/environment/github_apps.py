"""The GitHub Apps Menairos trusts, by their ids (hito-1.md 1.3 and 2.3).

Every id is a constant, never a parameter or a setting (hito-1.md 1.3): a name
of a deleted App can be taken by another one, whose bot has the same login.
The ruleset of the automatic mode requires each check from one of them
(``integration_id``), and the merge job reads each check from the same one.
"""

APP_NAME = "menairos-agente"
APP_ID = 5980951
"""The App's id: ``performed_via_github_app.id`` of what it writes (seen in T-26).

It creates the checks ``revision`` and ``politica``."""
APP_BOT_ID = 362780672
"""The id of the App's bot user, ``menairos-agente[bot]`` (seen in T-26)."""
ACTIONS_APP_ID = 15368
"""GitHub Actions (``GET /apps/github-actions``, T-10): it creates the check ``ci``."""
CODE_SCANNING_APP_ID = 57789
"""GitHub Advanced Security (``GET /apps/github-advanced-security``, T-10): it
creates the check ``CodeQL`` of a pull request with the default setup."""
