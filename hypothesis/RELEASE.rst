RELEASE_TYPE: patch

This patch fixes a bug in :ref:`the Ghostwriter <ghostwriter>` where generated
tests could change a lambda parameter reference, such as ``text``, to a strategy
reference, such as ``st.text`` (:issue:`5002`).

Thanks to Justin Guida for this fix!
