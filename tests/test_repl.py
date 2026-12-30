from __future__ import annotations

import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from lune import __version__
from lune.cli import main
from lune.diagnostics import DiagnosticError, SourceMap, format_diagnostic, format_exception
from lune.evaluator import LazyValue
from lune.messages import set_language
from lune.repl import ReplSession, repl_main, wants_more
from lune.typechecker import LuneTypeError


class ReplTests(unittest.TestCase):
    def test_expression_result(self) -> None:
        session = ReplSession()
        result = session.submit("1 + 2")
        self.assertEqual(result.kind, "value")
        self.assertEqual(result.message, "3 : Int")

    def test_list_result_uses_lisp_style_display(self) -> None:
        session = ReplSession()
        result = session.submit("(1 2)")
        self.assertEqual(result.message, "(1 2) : List[Int]")

    def test_string_result_uses_lune_display(self) -> None:
        session = ReplSession()
        result = session.submit('"Ada"')
        self.assertEqual(result.message, '"Ada" : String')

    def test_session_keeps_let_binding(self) -> None:
        session = ReplSession()
        self.assertEqual(session.submit("let x = 40").message, "ok")
        self.assertEqual(session.submit("x + 2").message, "42 : Int")
        self.assertEqual(session.submit(":type x").message, "x : Int")

    def test_session_keeps_function_binding(self) -> None:
        session = ReplSession()
        source = """
def add(x: Int, y: Int): Int =
    x + y
"""
        self.assertEqual(session.submit(source).message, "ok")
        self.assertEqual(session.submit("add(20, 22)").message, "42 : Int")

    def test_session_keeps_type_binding_and_match(self) -> None:
        session = ReplSession()
        session.submit("""
type Option[T] =
    | Some(value: T)
    | None
""")
        session.submit("""
def getOrElse[T](option: Option[T], defaultValue: T): T =
    match option:
        | Some(value) -> value
        | None -> defaultValue
""")
        self.assertEqual(session.submit("getOrElse(Some(42), 0)").message, "42 : Int")

    def test_function_values_display_short_form(self) -> None:
        session = ReplSession()
        session.submit("""
def add(x: Int, y: Int): Int =
    x + y
""")
        self.assertEqual(session.submit("add").message, "<fn add> : Int -> Int -> Int")
        self.assertEqual(session.submit("add(1)").message, "<fn add> : Int -> Int")
        self.assertEqual(session.submit("fn x: Int -> x").message, "<fn> : Int -> Int")
        self.assertEqual(session.submit("println").message, "<fn println> : Any -> Unit")
        self.assertEqual(session.submit("Some").message, "<fn Some> : [T] T -> Option[T]")

    def test_type_error_does_not_bind_name(self) -> None:
        session = ReplSession()
        with self.assertRaises(LuneTypeError):
            session.submit("let bad: Int = true")
        env_message = session.submit(":env").message
        self.assertNotIn("bad :", env_message)
        self.assertIn("Some : [T] T -> Option[T]", env_message)
        self.assertIn("range : Int -> Int -> List[Int]", env_message)

    def test_commands(self) -> None:
        session = ReplSession()
        self.assertIn(":help", session.submit(":help").message)
        self.assertEqual(session.submit(":q").kind, "quit")

    def test_explain_command_supports_japanese(self) -> None:
        session = ReplSession()
        self.assertIn("未定義の名前", session.submit(":explain TYP0001 ja").message)
        self.assertIn("undefined name", session.submit(":explain TYP0001").message)
        self.assertEqual(session.submit(":explain TYP0001 de").kind, "error")

    def test_thunks_reports_states_without_forcing(self) -> None:
        session = ReplSession()
        session.submit("let x = 1 + 1")
        self.assertEqual(session.submit(":thunks").message, "x : unevaluated")
        # listing must not evaluate anything
        self.assertEqual(session.submit(":thunks").message, "x : unevaluated")
        session.submit("x")
        self.assertEqual(session.submit(":thunks").message, "x : evaluated = 2")

    def test_thunks_previews_infinite_stream_without_hanging(self) -> None:
        session = ReplSession()
        session.submit("let nat = naturalsFrom(1)")
        self.assertEqual(session.submit(":thunks nat").message, "nat : unevaluated")
        session.submit("head(nat)")
        self.assertEqual(session.submit(":thunks nat").message, "nat : evaluated = Cons(1, <thunk>)")

    def test_thunks_shows_memoized_failure(self) -> None:
        session = ReplSession()
        session.submit("let bad = 1 / 0")
        with self.assertRaises(Exception):
            session.submit("bad")
        message = session.submit(":thunks bad").message
        self.assertTrue(message.startswith("bad : failed = "), message)
        self.assertIn("division by zero", message)

    def test_thunks_failed_diagnostic_shows_its_code(self) -> None:
        from lune.evaluator import LuneRuntimeError, Thunk, ThunkState
        from lune.repl import _describe_binding

        thunk = Thunk(expr=None, env=None, state=ThunkState.FAILED, error=LuneRuntimeError("boom", code="RUN0005"))
        self.assertEqual(_describe_binding("z", thunk), "z : failed = error[RUN0005] boom")

    def test_thunks_name_lookup_and_edge_cases(self) -> None:
        session = ReplSession()
        self.assertIn("no thunks", session.submit(":thunks").message)
        session.submit("var v = 7")
        self.assertEqual(session.submit(":thunks v").message, "v : value = 7")
        self.assertIn("no thunks", session.submit(":thunks").message)
        self.assertEqual(session.submit(":thunks nosuch").kind, "error")
        self.assertEqual(session.submit(":thunks a b").message, "usage: :thunks [NAME]")

    def test_help_mentions_thunks(self) -> None:
        session = ReplSession()
        self.assertIn(":thunks", session.submit(":help").message)
        self.assertIn(":trace", session.submit(":help").message)

    def test_wants_more_detects_an_open_block(self) -> None:
        # the continuation rule is shared with the browser playground, which
        # drives ReplSession without going through repl_main
        for line in ("let f =", "if x > 0:", "let g = fn x ->", "let h =   "):
            with self.subTest(line=line):
                self.assertTrue(wants_more(line))
        for line in ("1 + 2", "let a = 1", ":help", ""):
            with self.subTest(line=line):
                self.assertFalse(wants_more(line))

    def test_trace_command_shows_forcing_and_memoization(self) -> None:
        session = ReplSession()
        self.assertEqual(session.submit(":trace").message, "trace is off")
        self.assertEqual(session.submit(":trace on").message, "trace on")
        # declarations are lazy: nothing is forced, so nothing is traced
        self.assertEqual(session.submit("let x = 1 + 1").message, "ok")
        message = session.submit("x + 1").message
        self.assertTrue(message.startswith("force x + 1"), message)
        self.assertIn("  force 1 + 1", message)
        self.assertTrue(message.endswith("3 : Int"), message)
        self.assertIn("memo 1 + 1 => 2", session.submit("x").message)
        self.assertEqual(session.submit(":trace off").message, "trace off")
        self.assertEqual(session.submit("x").message, "2 : Int")
        self.assertEqual(session.submit(":trace bogus").kind, "error")

    def test_session_refuses_assignment_to_a_let(self) -> None:
        """Issue #117: the REPL used to accept `a = 2` and overwrite the binding."""
        session = ReplSession()
        self.assertEqual(session.submit("let a = 1").message, "ok")
        with self.assertRaises(LuneTypeError) as context:
            session.submit("a = 2")
        self.assertEqual(context.exception.diagnostic.code, "TYP0013")
        # and the binding really is untouched
        self.assertEqual(session.submit("a").message, "1 : Int")

    def test_session_allows_assignment_to_a_var(self) -> None:
        session = ReplSession()
        self.assertEqual(session.submit("var a = 1").message, "ok")
        self.assertEqual(session.submit("a = 2").message, "2 : Int")
        self.assertEqual(session.submit("a").message, "2 : Int")

    def test_interactive_loop_smoke(self) -> None:
        stdin = io.StringIO("1 + 2\n:q\n")
        stdout = io.StringIO()
        stderr = io.StringIO()
        code = repl_main(stdin, stdout, stderr)
        self.assertEqual(code, 0)
        self.assertIn("3 : Int", stdout.getvalue())
        self.assertEqual(stderr.getvalue(), "")

    def test_interrupt_abandons_the_input_but_keeps_the_session(self) -> None:
        stdin = io.StringIO("let x = 41\nx\nx + 1\n:q\n")
        stdout, stderr = io.StringIO(), io.StringIO()
        with mock.patch("lune.repl.format_value", side_effect=[KeyboardInterrupt, "42"]):
            code = repl_main(stdin, stdout, stderr)
        self.assertEqual(code, 0)
        self.assertIn("42 : Int", stdout.getvalue())
        self.assertEqual(stderr.getvalue(), "\ninterrupted\n")

    def test_interrupt_leaves_the_thunk_unevaluated(self) -> None:
        # Left "evaluating", the next force would be reported as RUN0005.
        session = ReplSession()
        session.submit("let x = 1 + 1")
        with mock.patch("lune.evaluator.eval_expr", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                session.submit("x")
        self.assertEqual(session.submit(":thunks x").message, "x : unevaluated")
        self.assertEqual(session.submit("x").message, "2 : Int")

    def test_interrupt_leaves_the_lazy_value_unevaluated(self) -> None:
        compute = mock.Mock(side_effect=[KeyboardInterrupt, 7])
        lazy = LazyValue(compute)
        with self.assertRaises(KeyboardInterrupt):
            lazy.force()
        self.assertEqual(lazy.force(), 7)


class ReplForwardReferenceTests(unittest.TestCase):
    """Top-level `let`/`def` are lazy, so they may mention names defined later.

    A file accepts `let main = greet("w")` above `def greet`, and the REPL is
    the same module built up one input at a time, so the first input must not
    be an error. The binding waits; its type check runs when `greet` arrives.
    """

    def setUp(self) -> None:
        set_language("en")

    GREET = 'def greet(name: String): String =\n    "hello, " + name\n'

    def test_let_waits_for_a_later_definition(self) -> None:
        session = ReplSession()
        result = session.submit('let main = greet("world")')
        self.assertEqual(result.kind, "ok")
        self.assertIn("`greet` is not defined yet", result.message)
        self.assertEqual(session.submit(":type main").message, "main : ? (waiting for greet)")
        result = session.submit(self.GREET)
        self.assertIn("`main` is now checked: String", result.message)
        self.assertEqual(session.submit("main").message, '"hello, world" : String')
        self.assertEqual(session.submit(":type main").message, "main : String")

    def test_def_waits_for_a_later_definition(self) -> None:
        session = ReplSession()
        self.assertEqual(session.submit("def twice(n: Int): Int =\n    add(n, n)\n").kind, "ok")
        session.submit("def add(a: Int, b: Int): Int =\n    a + b\n")
        self.assertEqual(session.submit("twice(21)").message, "42 : Int")

    def test_using_a_waiting_name_reports_the_missing_one(self) -> None:
        session = ReplSession()
        session.submit('let main = greet("world")', "<repl:1>")
        with self.assertRaises(DiagnosticError) as caught:
            session.submit("main", "<repl:2>")
        diagnostic = caught.exception.diagnostic
        self.assertEqual(diagnostic.code, "TYP0001")
        self.assertIn("greet", diagnostic.message)
        # points at the input that introduced the reference, not at `main`
        self.assertEqual(diagnostic.primary.span.filename, "<repl:1>")
        self.assertIn("`main` is waiting for `greet`", " ".join(diagnostic.hints))
        # nothing was forced: the thunk is intact and runs once greet exists
        self.assertEqual(session.submit(":thunks main").message, "main : unevaluated")
        session.submit(self.GREET)
        self.assertEqual(session.submit("main").message, '"hello, world" : String')

    def test_chain_of_forward_references_resolves_in_one_step(self) -> None:
        session = ReplSession()
        session.submit("let a = f() + 1")
        session.submit("def f(): Int =\n    g() * 2\n")
        self.assertEqual(session.submit(":type a").message, "a : ? (waiting for f)")
        result = session.submit("def g(): Int =\n    20\n")
        self.assertIn("`f` is now checked: () -> Int", result.message)
        self.assertIn("`a` is now checked: Int", result.message)
        self.assertEqual(session.submit("a").message, "41 : Int")

    def test_a_later_definition_can_still_make_the_binding_ill_typed(self) -> None:
        session = ReplSession()
        session.submit("let n = size() + 1")
        result = session.submit('def size(): String =\n    "big"\n')
        self.assertEqual(result.kind, "ok")
        self.assertEqual([w.code for w in result.warnings], ["TYP0003"])
        self.assertIn("`n` was waiting for `size`", " ".join(result.warnings[0].hints))
        self.assertEqual(session.submit(":type n").message, "n : ? (failed: TYP0003)")
        with self.assertRaises(DiagnosticError) as caught:
            session.submit("n")
        self.assertEqual(caught.exception.diagnostic.code, "TYP0003")
        # reported once, not again on every later input
        self.assertEqual(session.submit("let unrelated = 1").warnings, ())
        # defining the name again retries the binding
        result = session.submit("def size(): Int =\n    41\n")
        self.assertIn("`n` is now checked: Int", result.message)
        self.assertEqual(session.submit("n").message, "42 : Int")

    def test_only_what_a_file_could_use_early_resolves_a_binding(self) -> None:
        # In a file `let n = size + 1` above `let size = 41` is TYP0001: only a
        # `def` with a return type (and a constructor) is predeclared. The REPL
        # gives the same answer once it learns what `size` is.
        cases = [
            ("let size = 41", "is a `let`"),
            ("var size = 41", "is a `var`"),
            ("def size() =\n    41\n", "has no return type"),
        ]
        for source, reason in cases:
            with self.subTest(source=source):
                session = ReplSession()
                session.submit("let n = size + 1" if "def" not in source else "let n = size() + 1", "<repl:1>")
                result = session.submit(source, "<repl:2>")
                self.assertEqual(result.kind, "ok")
                self.assertEqual([w.code for w in result.warnings], ["TYP0001"])
                diagnostic = result.warnings[0]
                self.assertEqual(diagnostic.primary.span.filename, "<repl:1>")
                self.assertIn(reason, " ".join(diagnostic.hints))
                self.assertEqual(session.submit(":type n").message, "n : ? (failed: TYP0001)")
                with self.assertRaises(DiagnosticError) as caught:
                    session.submit("n")
                self.assertEqual(caught.exception.diagnostic.code, "TYP0001")

    def test_a_let_declared_after_the_binding_stays_hidden_from_it(self) -> None:
        # `b` exists by the time `f` arrives, but a file would read
        # `let a = f() + b` above `let b = 1` and reject it.
        session = ReplSession()
        session.submit("let a = f() + b")
        session.submit("let b = 1")
        result = session.submit("def f(): Int =\n    1\n")
        self.assertEqual([w.code for w in result.warnings], ["TYP0001"])
        self.assertIn("`b` is a `let`", " ".join(result.warnings[0].hints))

    def test_mutual_recursion_across_inputs(self) -> None:
        session = ReplSession()
        session.submit("let main = isEven(10)")
        session.submit("def isEven(n: Int): Bool =\n    if n == 0 then true else isOdd(n - 1)\n")
        self.assertEqual(session.submit(":type isEven").message, "isEven : ? (waiting for isOdd)")
        result = session.submit("def isOdd(n: Int): Bool =\n    if n == 0 then false else isEven(n - 1)\n")
        self.assertIn("`isEven` is now checked: Int -> Bool", result.message)
        self.assertIn("`main` is now checked: Bool", result.message)
        self.assertEqual(session.submit("main").message, "true : Bool")

    def test_mutual_recursion_that_still_waits_on_a_third_name(self) -> None:
        session = ReplSession()
        session.submit("def f(n: Int): Int =\n    g(n)\n")
        result = session.submit("def g(n: Int): Int =\n    f(n) + h(n)\n")
        self.assertIn("`h` is not defined yet; `g` will be checked once it is", result.message)
        result = session.submit("def h(n: Int): Int =\n    n\n")
        self.assertIn("`g` is now checked", result.message)
        self.assertIn("`f` is now checked", result.message)

    def test_var_stays_assignable_after_a_type_error(self) -> None:
        session = ReplSession()
        session.submit("var v = 1")
        with self.assertRaises(LuneTypeError):
            session.submit("nosuch")
        session.submit("v = 2")
        self.assertEqual(session.submit("v").message, "2 : Int")

    def test_strict_and_pattern_bindings_do_not_wait(self) -> None:
        session = ReplSession()
        for source in ("strict let x = nosuch", "var v = nosuch", "let (p, q) = nosuch"):
            with self.subTest(source=source), self.assertRaises(LuneTypeError) as caught:
                session.submit(source)
            self.assertEqual(caught.exception.diagnostic.code, "TYP0001")

    def test_expressions_and_known_names_are_still_checked_eagerly(self) -> None:
        session = ReplSession()
        with self.assertRaises(LuneTypeError):
            session.submit("nosuch + 1")
        session.submit("let x = 1")
        # `x` is known, so a type error against it is not a forward reference
        with self.assertRaises(LuneTypeError) as caught:
            session.submit('let y: String = x')
        self.assertEqual(caught.exception.diagnostic.code, "TYP0003")

    def test_redefinition_supersedes_a_waiting_binding(self) -> None:
        session = ReplSession()
        session.submit("let main = nosuch")
        self.assertEqual(session.submit("let main = 1").message, "ok")
        self.assertEqual(session.submit("main").message, "1 : Int")
        self.assertNotIn("waiting", session.submit(":env").message)

    def test_env_lists_waiting_bindings(self) -> None:
        session = ReplSession()
        session.submit('let main = greet("world")')
        self.assertIn("main : ? (waiting for greet)", session.submit(":env").message)

    def test_japanese_note(self) -> None:
        session = ReplSession()
        session.submit(":lang ja")
        try:
            result = session.submit('let main = greet("world")')
            self.assertIn("`greet` はまだ定義されていません", result.message)
        finally:
            set_language("en")


class ReplSpanTests(unittest.TestCase):
    """Expression input is parsed wrapped in `let __repl_value = `, but rendered unwrapped.

    Spans must be mapped back onto the line the user typed, or every caret sits
    len("let __repl_value = ") columns too far right.
    """

    def _render_diagnostic(self, inputs: list[str]) -> str:
        """Feed `inputs` to one session and render the first diagnostic they produce."""
        session = ReplSession()
        source_map = SourceMap()
        for index, source in enumerate(inputs, 1):
            filename = f"<repl:{index}>"
            source_map.add(filename, source)
            try:
                result = session.submit(source, filename)
            except Exception as exc:
                return format_exception(exc, source_map)
            if result.warnings:
                return format_diagnostic(result.warnings[0], source_map)
        self.fail(f"expected a diagnostic from {inputs[-1]!r}")

    def _caret_column(self, rendered: str) -> int:
        """1-based column of the first caret, relative to the quoted source line."""
        for line in rendered.splitlines():
            if line.lstrip().startswith("| ") and "^" in line:
                gutter = line.index("| ") + len("| ")
                return line.index("^") - gutter + 1
        self.fail(f"no caret line in:\n{rendered}")

    def test_expression_caret_points_at_the_offending_token(self) -> None:
        source = 'User("a")'
        rendered = self._render_diagnostic(["record User:\n    name: String", source])
        self.assertIn("error[REC0006]", rendered)
        column = source.index('"a"') + 1
        self.assertEqual(self._caret_column(rendered), column)
        self.assertIn(f"--> <repl:2>:1:{column}", rendered)

    def test_expression_caret_points_at_undefined_name(self) -> None:
        source = "1 + nosuch"
        rendered = self._render_diagnostic([source])
        self.assertIn("error[TYP0001]", rendered)
        column = source.index("nosuch") + 1
        self.assertEqual(self._caret_column(rendered), column)
        self.assertIn(f"--> <repl:1>:1:{column}", rendered)

    def test_unparsable_expression_caret_points_at_the_offending_token(self) -> None:
        # the wrapped re-parse fails too, so its span needs the same treatment
        source = "40 + $2"
        rendered = self._render_diagnostic([source])
        self.assertIn("error[LXL0001]", rendered)
        column = source.index("$") + 1
        self.assertEqual(self._caret_column(rendered), column)
        self.assertIn(f"--> <repl:1>:1:{column}", rendered)

    def test_multiline_expression_shifts_only_the_first_line(self) -> None:
        # the wrapper adds no newline, so lines after the first keep their columns
        source = "match Some(1):\n    | Some(v) -> nosuch\n    | None -> 0"
        rendered = self._render_diagnostic([source])
        self.assertIn("error[TYP0001]", rendered)
        column = source.splitlines()[1].index("nosuch") + 1
        self.assertEqual(self._caret_column(rendered), column)
        self.assertIn(f"--> <repl:1>:2:{column}", rendered)

    def test_declaration_input_spans_are_untouched(self) -> None:
        source = "let bad: Int = true"
        rendered = self._render_diagnostic([source])
        column = source.index("true") + 1
        self.assertEqual(self._caret_column(rendered), column)


class CliReplFallbackTests(unittest.TestCase):
    """`lune` starts the REPL when no file/subcommand remains after global flags."""

    def tearDown(self) -> None:
        set_language("en")

    def _run_main(self, argv: list[str], input_text: str, lune_lang: str | None = None) -> tuple[int, str, str]:
        stdin = io.StringIO(input_text)
        stdout = io.StringIO()
        stderr = io.StringIO()
        with mock.patch.dict(os.environ):
            os.environ.pop("LUNE_LANG", None)
            if lune_lang is not None:
                os.environ["LUNE_LANG"] = lune_lang
            with mock.patch.object(sys, "stdin", stdin), redirect_stdout(stdout), redirect_stderr(stderr):
                code = main(argv)
        return code, stdout.getvalue(), stderr.getvalue()

    def test_no_args_starts_repl(self) -> None:
        code, out, err = self._run_main([], "1 + 2\n:q\n")
        self.assertEqual(code, 0)
        self.assertIn(f"Lune v{__version__} REPL", out)
        self.assertIn("3 : Int", out)
        self.assertEqual(err, "")

    def test_lang_only_starts_repl_in_japanese(self) -> None:
        code, out, err = self._run_main(["--lang", "ja"], "1 + 2\n:lang\n:q\n")
        self.assertEqual(code, 0)
        self.assertIn("3 : Int", out)
        self.assertIn("language is ja", out)
        self.assertEqual(err, "")

    def test_lune_lang_env_sets_repl_language(self) -> None:
        code, out, err = self._run_main([], ":lang\nnosuch\n:q\n", lune_lang="ja")
        self.assertEqual(code, 0)
        self.assertIn("language is ja", out)
        self.assertIn("未定義の名前: nosuch", err)

    def test_module_path_reaches_the_repl(self) -> None:
        """`--module-path` is a global option; the REPL's import obeys it too."""
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "math.lune").write_text(MATH_MODULE, encoding="utf-8")
            code, out, err = self._run_main(["--repl", "--module-path", tmp], "import math\nadd(2, 3)\n:q\n")
        self.assertEqual(code, 0)
        self.assertIn("5 : Int", out)
        self.assertEqual(err, "")


MATH_MODULE = """module math

def add(a: Int, b: Int): Int =
    a + b
"""


class ReplImportTests(unittest.TestCase):
    """`import` used to be accepted and ignored (issue #107).

    The typechecker bound the imported *name* to `Any`, so the REPL answered
    `ok` and then reported every function in the module as undefined.
    """

    def setUp(self) -> None:
        set_language("en")
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        (self.dir / "math.lune").write_text(MATH_MODULE, encoding="utf-8")
        self.addCleanup(self.tmp.cleanup)

    def session(self) -> ReplSession:
        return ReplSession([self.dir])

    def submit(self, session: ReplSession, *lines: str) -> list[str]:
        return [session.submit(line).message for line in lines]

    def test_an_imported_function_can_be_called(self) -> None:
        messages = self.submit(self.session(), "import math", "add(1, 2)")
        self.assertEqual(messages[0], "ok")
        self.assertEqual(messages[1], "3 : Int")

    def test_the_imported_name_is_not_shadowed_by_any(self) -> None:
        """`import math` must not leave `math : Any` hiding the real names."""
        session = self.session()
        session.submit("import math")
        self.assertIn("add", session.type_env.values)
        self.assertNotIn("math", session.type_env.values)

    def test_a_missing_module_is_reported_like_the_cli(self) -> None:
        with self.assertRaises(DiagnosticError) as caught:
            self.session().submit("import nosuch")
        self.assertEqual(caught.exception.diagnostic.code, "MOD0001")

    def test_a_module_that_declares_another_name_is_reported(self) -> None:
        (self.dir / "wrong.lune").write_text("module different\n\nlet a = 1\n", encoding="utf-8")
        with self.assertRaises(DiagnosticError) as caught:
            self.session().submit("import wrong")
        self.assertEqual(caught.exception.diagnostic.code, "MOD0003")

    def test_importing_twice_does_not_redefine(self) -> None:
        session = self.session()
        session.submit("import math")
        self.assertEqual(session.submit("import math").message, "ok")
        self.assertEqual(session.submit("add(4, 5)").message, "9 : Int")

    def test_transitive_imports_are_loaded(self) -> None:
        (self.dir / "outer.lune").write_text(
            "module outer\n\nimport math\n\ndef twice(n: Int): Int =\n    add(n, n)\n", encoding="utf-8"
        )
        session = self.session()
        session.submit("import outer")
        self.assertEqual(session.submit("twice(21)").message, "42 : Int")

    def test_an_external_import_stays_opaque(self) -> None:
        """java.* has no file to load; the tail name is still bound as Any."""
        session = self.session()
        self.assertEqual(session.submit("import java.time.LocalDate").message, "ok")
        self.assertIn("LocalDate", session.type_env.values)

    def test_a_diagnostic_in_an_imported_module_can_be_rendered(self) -> None:
        """The imported source must reach the caller's SourceMap, or the
        diagnostic prints without the line it is pointing at."""
        (self.dir / "broken.lune").write_text("module broken\n\nlet a = nope + 1\n", encoding="utf-8")
        source_map = SourceMap()
        with self.assertRaises(DiagnosticError) as caught:
            ReplSession([self.dir], source_map).submit("import broken")
        rendered = format_exception(caught.exception, source_map)
        self.assertIn("nope", rendered)
        self.assertIn("let a = nope + 1", rendered)  # the source line itself


if __name__ == "__main__":
    unittest.main()
