RELEASE_TYPE: patch

This patch fixes :ref:`the Ghostwriter <ghostwriter>` mistaking parts of a user’s
literals, lambda bodies, or f-strings for internal strategy filters or
unavailable lambda source when generating a test.

It also makes the type annotation which the Ghostwriter writes for an argument
shared by several functions list their annotations in the order of those
functions.  Previously, the order could change from one run to the next.

Thanks to Justin Guida for this fix!
