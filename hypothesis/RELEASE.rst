RELEASE_TYPE: patch

This patch fixes :doc:`the Ghostwriter <ghostwriter>` changing literal values
containing ``builtins.`` or ``__main__.`` when generating tests (:issue:`5003`).

Thanks to Justin Guida for reporting and fixing this issue!
