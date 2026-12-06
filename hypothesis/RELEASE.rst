RELEASE_TYPE: patch

This patch fixes :ref:`the Ghostwriter <ghostwriter>` mistaking parts of a user’s
literals, lambda bodies, or f-strings for internal strategy filters or
unavailable lambda source when generating a test.

It also fixes generated tests for parameters drawn from a fixed set of values,
which could merge distinct functions that share a name, lose the arguments of a
parametrised type, or abbreviate a large collection.

Thanks to Justin Guida for this fix!
