RELEASE_TYPE: patch

This patch fixes :ref:`the Ghostwriter <ghostwriter>` mistaking parts of a user’s
literals, lambda bodies, or f-strings for internal strategy filters or
unavailable lambda source when generating a test.

It also stops the Ghostwriter from modifying a strategy registered for a type
when that strategy was made by a function which is itself named ``from_type``.

Thanks to Justin Guida for this fix!
