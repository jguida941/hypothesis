RELEASE_TYPE: patch

This patch fixes :ref:`the Ghostwriter <ghostwriter>` mistaking parts of a user’s
literals, lambda bodies, or f-strings for internal strategy filters or
unavailable lambda source when generating a test.

It also defers calculating the ``repr`` of a function passed to ``.map()`` or
``.filter()`` until the ``repr`` of the resulting strategy is needed, in some
cases where it was previously calculated immediately.

Thanks to Justin Guida for this fix!
