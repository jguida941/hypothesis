RELEASE_TYPE: patch

This patch fixes :ref:`the Ghostwriter <ghostwriter>` mistaking parts of a user’s
literals, lambda bodies, or f-strings for internal strategy filters or
unavailable lambda source when generating a test.

It also makes the type annotation which the Ghostwriter writes for an argument
shared by several functions list their annotations in the order of those
functions.  Previously, the order could change from one run to the next.

It also stops the Ghostwriter from modifying a strategy registered for a type
when that strategy was made by a function which is itself named ``from_type``.

It also defers calculating the ``repr`` of a function passed to ``.map()`` or
``.filter()`` until the ``repr`` of the resulting strategy is needed, in some
cases where it was previously calculated immediately.

It also fixes generated tests which referred to an object by a name that was
not imported, or that was bound to a different object: distinct functions that
share a name, objects that share a name with something else which the test
imports, methods, partial functions, enum members, values nested inside other
strategies, and parametrised types or large collections used as values.
Names used inside a lambda function are now imported or qualified according to
the objects they refer to, including a lambda function held by a partial
function or by a collection.  An instance of a dataclass is written from the
objects its fields hold, if calling the dataclass with them does nothing else.

It also fixes the type annotations which the Ghostwriter writes for the
arguments of a test when an annotation holds a nested class, an enum member,
a number with a fractional part, or an instance of a class.  Previously the
generated test could name something that was not imported, try to import
something that is not a module, or not be written at all.  An annotation which
cannot be written is left out, and so is the annotation of an argument shared
by several functions if any part of it cannot be written.

It also fixes generated tests for a function with a default value which
cannot be written as source code, such as an instance of a class whose ``repr``
does not build an equal object.  The test now passes the default which the
function itself holds.  Previously it could pass a different object, use a name
which was not imported, or leave ``st.nothing()`` to be filled in.
Any other value which cannot be written is left as ``st.nothing()`` to be
filled in, and is no longer written as whatever its ``repr`` evaluates to.
A lambda function is written only if each name it uses can be
imported or belongs to the module which defines the lambda.
A default which holds one mutable object in two places is passed as the
function holds it too, so that the two remain one object.

Thanks to Justin Guida for this fix!
