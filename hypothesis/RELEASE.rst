RELEASE_TYPE: patch

This patch fixes :ref:`the Ghostwriter <ghostwriter>` mistaking parts of a user’s
literals, lambda bodies, or f-strings for internal strategy filters or
unavailable lambda source when generating a test.

It also fixes generated tests which referred to an object by a name that was
not imported, or that was bound to a different object: distinct functions that
share a name, methods, partial functions, enum members, values nested inside
other strategies, and parametrised types or large collections used as values.
Names used inside a lambda function are now imported or qualified according to
the objects they refer to.

Thanks to Justin Guida for this fix!
