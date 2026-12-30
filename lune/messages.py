"""Message catalog for diagnostic text (messages, labels, hints).

Every user-facing diagnostic string is built through `t(key, **params)` so the
whole compiler can speak more than one language. The English text is the
source of truth (tests assert against it); the Japanese text must cover every
key — parity is enforced by tests/test_messages.py, which also scans the
source tree so that a `t("...")` call with an unknown key cannot ship.

The active language is process-wide state, set once at the entry points
(CLI `--lang`, REPL `:lang`, playground selector) via `set_language`. The
CLI entry point also honors the `LUNE_LANG` environment variable (en/ja)
as the default; an explicit `--lang` flag overrides it, and invalid values
fall back to English.
"""

from __future__ import annotations

LANGUAGES = ("en", "ja")

_current = "en"


def set_language(lang: str) -> None:
    global _current
    _current = lang if lang in LANGUAGES else "en"


def get_language() -> str:
    return _current


def t(key: str, **params: object) -> str:
    en, ja = MESSAGES[key]
    template = ja if _current == "ja" else en
    return template.format(**params) if params else template


# key: (english, japanese)
MESSAGES: dict[str, tuple[str, str]] = {
    # --- lexer / layout ---
    "lex.tabs-in-indentation": ("tabs are not allowed in indentation", "インデントにタブは使えません"),
    "lex.use-spaces": ("use spaces for indentation", "インデントにはスペースを使う"),
    "lex.replace-tabs": ("replace tabs with spaces", "行頭のタブをスペースに置き換えてください"),
    "lex.unterminated-block-comment": ("unterminated block comment", "ブロックコメントが閉じていません"),
    "lex.unterminated-string": ("unterminated string literal", "文字列リテラルが閉じていません"),
    "lex.char-literal-one": (
        "character literal must contain exactly one character",
        "文字リテラルの中身はちょうど 1 文字でなければなりません",
    ),
    "lex.unexpected-character": ("unexpected character {ch}", "予期しない文字 {ch}"),
    "label.unexpected-character": ("unexpected character", "予期しない文字"),
    "lay.bad-indentation": (
        "indentation does not match any outer indentation level",
        "インデントがどの外側のインデントレベルとも一致しません",
    ),
    "label.bad-indentation": ("indentation does not match an outer level", "外側のレベルと揃っていない"),
    "lay.unmatched-delimiter": ("unmatched closing delimiter", "対応しない閉じ括弧です"),
    "label.unmatched-delimiter": ("unmatched closing delimiter", "対応する開き括弧がない"),
    # --- parser ---
    "prs.expected-token": ("expected {expected}, got {got}", "{expected} が必要ですが、{got} が見つかりました"),
    "label.expected-token": ("expected {expected}", "{expected} が必要"),
    "label.unexpected-token": ("unexpected token", "予期しないトークン"),
    "prs.expected-top-level": (
        "expected top-level declaration, got {got}",
        "トップレベル宣言が必要ですが、{got} が見つかりました",
    ),
    "prs.expected-newline": ("expected newline or end of block", "改行またはブロックの終わりが必要です"),
    "prs.expected-expression": ("expected expression, got {got}", "式が必要ですが、{got} が見つかりました"),
    "prs.expected-pattern": ("expected pattern, got {got}", "パターンが必要ですが、{got} が見つかりました"),
    "prs.param-annotation": ("parameter requires a type annotation", "引数には型注釈が必要です"),
    # --- modules ---
    "mod.cyclic-import": ("cyclic module import detected: {cycle}", "モジュールの循環 import を検出しました: {cycle}"),
    "label.cyclic-import": ("this import closes the cycle", "この import が循環を閉じている"),
    "mod.declaration-mismatch": (
        "module declaration mismatch: expected {expected}, got {got}",
        "module 宣言の不一致: {expected} のはずが {got} でした",
    ),
    "label.declaration-mismatch": ("module name does not match the import path", "モジュール名が import パスと一致しない"),
    "hint.declaration-mismatch": (
        "change the declaration to `module {expected}` or import it as `{got}`",
        "宣言を `module {expected}` に直すか、`{got}` として import してください",
    ),
    "mod.not-found": ("module not found: {path}", "モジュールが見つかりません: {path}"),
    "label.module-not-found": ("no matching .lune file was found", "対応する .lune ファイルが見つからない"),
    "hint.module-searched": ("searched: {roots}", "検索した場所: {roots}"),
    "mod.unreadable": ("failed to read module file: {path}", "モジュールファイルを読み取れませんでした: {path}"),
    "label.module-unreadable": ("module file could not be read", "ファイルを読み取れない"),
    # --- Python interop (documents/PYTHON_INTEROP_SPEC.md) ---
    "mod.python-not-found": ("Python module not found: {name}", "Python モジュールが見つかりません: {name}"),
    "label.python-not-found": (
        "not installed in the Python that runs lune",
        "lune を動かしている Python にはインストールされていない",
    ),
    "hint.python-install": (
        "install it with `{python} -m pip install {package}` (this is the Python that runs lune)",
        "`{python} -m pip install {package}` でインストールできます（lune を動かしている Python です）",
    ),
    "hint.python-playground": (
        "in the Playground, only packages that Pyodide provides can be imported (NumPy, SciPy, pandas, scikit-learn and more)",
        "Playground で import できるのは Pyodide が提供するパッケージだけです（NumPy・SciPy・pandas・scikit-learn など）",
    ),
    "mod.python-disabled": ("Python imports are disabled: {name}", "Python の import は無効になっています: {name}"),
    "label.python-disabled": ("Python imports are turned off", "Python の import が無効"),
    "hint.python-disabled": (
        "they were turned off with `--no-python` or `LUNE_PYTHON=off`",
        "`--no-python` または `LUNE_PYTHON=off` で無効化されています",
    ),
    "run.python-exception": ("Python raised {exc}", "Python で例外が発生しました: {exc}"),
    "hint.py-traceback": (
        "run `lune` with `--py-traceback` to see the full Python traceback",
        "Python のトレースバック全体は `lune --py-traceback` で表示できます",
    ),
    "run.py-unconvertible": (
        "a Lune value of type {type} cannot be passed to Python",
        "{type} 型の Lune の値は Python に渡せません",
    ),
    "hint.py-callback": (
        "Python calls a function with Py values: declare its parameters as Py, or leave a lambda's unannotated, and convert inside, e.g. `fn x -> asInt(x) + 1`",
        "Python は関数を Py の値で呼びます。引数は Py と宣言するか、ラムダなら注釈を省き、中で変換してください（例: `fn x -> asInt(x) + 1`）",
    ),
    "hint.py-callback-result": (
        "the function returns {type}, which Python cannot receive",
        "この関数は {type} を返しますが、Python はそれを受け取れません",
    ),
    "hint.py-convertible": (
        "Python accepts Int, Double, String, Bool, Unit, null, Lists and Tuples built from them, Py values, and functions that take Py",
        "Python に渡せるのは Int・Double・String・Bool・Unit・null と、それらからなる List・Tuple、Py の値、そして Py を受け取る関数です",
    ),
    "run.py-convert": (
        "{fn}: a Python {pytype} cannot be converted to {type}",
        "{fn}: Python の {pytype} は {type} に変換できません",
    ),
    "hint.py-item": (
        "a NumPy array with one element becomes a scalar with `.item()`; `pyStr(...)` shows what the value is",
        "要素が 1 つの NumPy 配列は `.item()` でスカラーにできます。値の中身は `pyStr(...)` で確かめられます",
    ),
    "run.py-expected-py": ("{fn} expects a Py value, got {type}", "{fn} には Py の値が必要ですが、{type} が与えられました"),
    "run.py-not-iterable": ("a Python {pytype} cannot be iterated", "Python の {pytype} は反復できません"),
    "run.py-equality": (
        "cannot tell whether two Python values are equal: `==` gave a {pytype}, not a bool",
        "2 つの Python の値が等しいか決められません: `==` の結果が bool ではなく {pytype} でした",
    ),
    "hint.py-array-equal": (
        "compare whole arrays with `np.array_equal(a, b)`",
        "配列全体の比較には `np.array_equal(a, b)` を使ってください",
    ),
    "run.py-duplicate-kwarg": (
        "keyword argument `{name}` is given more than once",
        "キーワード引数 `{name}` が 2 回以上指定されています",
    ),
    "run.py-slice-bound": ("pySlice bounds must be Int or null, got {type}", "pySlice の範囲は Int か null ですが、{type} が与えられました"),
    "run.unsupported-index": (
        "indexing with `[]` works only on Python values (Py), not on {type}",
        "`[]` による添字は Python の値 (Py) にしか使えません。{type} には使えません",
    ),
    "typ.unsupported-index": (
        "indexing with `[]` works only on Python values (Py), not on {type}",
        "`[]` による添字は Python の値 (Py) にしか使えません。{type} には使えません",
    ),
    "label.unsupported-index": ("not a Python value", "Python の値ではない"),
    "hint.index-lists": (
        "for a List, take elements apart with `match`, `head` or `drop`",
        "List の要素は `match`・`head`・`drop` で取り出してください",
    ),
    "typ.py-unconvertible": (
        "a value of type {type} cannot be passed to Python",
        "{type} 型の値は Python に渡せません",
    ),
    "label.py-unconvertible": ("this value has no Python counterpart", "Python に対応する値がない"),
    "hint.py-convert": (
        "use `{fn}(...)` to convert a Python value to {type}",
        "Python の値は `{fn}(...)` で {type} に変換できます",
    ),
    "hint.py-as-list": (
        "`asList(...)` gives a List[Py]; convert its elements with `map`, e.g. `map(asList(xs), asInt)`",
        "`asList(...)` は List[Py] を返します。要素は `map` で変換してください（例: `map(asList(xs), asInt)`）",
    ),
    "hint.py-array-truth": (
        "to test all or any elements of an array, use `np.all(...)` or `np.any(...)`",
        "配列の全要素・いずれかの要素を調べるなら `np.all(...)` / `np.any(...)` を使ってください",
    ),
    "hint.py-as-nullable": (
        "`asNullable(...)` turns Python's None into null",
        "`asNullable(...)` は Python の None を null に変換します",
    ),
    "hint.to-py": (
        "a Lune value becomes a Py value with `toPy(...)`",
        "Lune の値は `toPy(...)` で Py の値にできます",
    ),
    # --- typechecker: names ---
    "typ.undefined-name": ("undefined name: {name}", "未定義の名前: {name}"),
    "typ.undefined-constructor": ("undefined constructor: {name}", "未定義のコンストラクタ: {name}"),
    "typ.undefined-record-type": ("undefined record type: {name}", "未定義のレコード型: {name}"),
    "label.name-not-defined": ("name is not defined", "この名前は定義されていない"),
    "hint.did-you-mean": ("did you mean `{name}`?", "もしかして `{name}` ですか?"),
    "fix.replace-with": ("replace with `{name}`", "`{name}` に置き換える"),
    # --- REPL: forward references in lazy top-level bindings ---
    "repl.deferred": (
        "`{missing}` is not defined yet; `{name}` will be checked once it is",
        "`{missing}` はまだ定義されていません。定義されたときに `{name}` を検査します",
    ),
    "repl.interrupted": ("interrupted", "中断しました"),
    "repl.resolved": ("`{name}` is now checked: {type}", "`{name}` の検査が完了しました: {type}"),
    "hint.waiting-for": (
        "`{name}` is waiting for `{missing}` to be defined",
        "`{name}` は `{missing}` の定義を待っています",
    ),
    "hint.pending-failed": (
        "`{name}` was waiting for `{missing}` and does not type-check now that it is defined",
        "`{name}` は `{missing}` を待っていましたが、定義されたあとの型検査に失敗しました",
    ),
    "hint.defined-too-late-let": (
        "`{name}` was waiting for `{missing}`, but `{missing}` is a `let`; as in a file, "
        "only a `def` with a return type can be used above its definition",
        "`{name}` は `{missing}` を待っていましたが、`{missing}` は `let` です。"
        "ファイルと同じく、定義より前で使えるのは戻り値型を書いた `def` だけです",
    ),
    "hint.defined-too-late-var": (
        "`{name}` was waiting for `{missing}`, but `{missing}` is a `var`; as in a file, "
        "only a `def` with a return type can be used above its definition",
        "`{name}` は `{missing}` を待っていましたが、`{missing}` は `var` です。"
        "ファイルと同じく、定義より前で使えるのは戻り値型を書いた `def` だけです",
    ),
    "hint.defined-too-late-def": (
        "`{name}` was waiting for `{missing}`, but `{missing}` has no return type; as in a file, "
        "only a `def` with a return type can be used above its definition",
        "`{name}` は `{missing}` を待っていましたが、`{missing}` には戻り値型がありません。"
        "ファイルと同じく、定義より前で使えるのは戻り値型を書いた `def` だけです",
    ),
    # --- typechecker: types ---
    "typ.expected-got": ("expected {expected}, got {actual}", "{expected} が必要ですが、{actual} が見つかりました"),
    "typ.context-expected-got": (
        "{context}: expected {expected}, got {actual}",
        "{context}: {expected} が必要ですが、{actual} が見つかりました",
    ),
    "label.expression-has-type": ("this expression has type {type}", "この式の型は {type}"),
    "label.function-body-has-type": ("function body has type {type}", "関数本体の型は {type}"),
    "label.element-has-type": ("this element has type {type}", "この要素の型は {type}"),
    "label.lambda-body-has-type": ("lambda body has type {type}", "ラムダ本体の型は {type}"),
    "label.annotation-rejects-expected": (
        "annotation {annotation} does not accept expected {expected}",
        "注釈 {annotation} は期待される型 {expected} を受け付けない",
    ),
    # --- typechecker: context strings (fill the {context} slot of the type
    #     errors above and the {label} slot of typ.annotation-required;
    #     operator contexts like `??` or `&&` stay raw — symbols need no
    #     translation) ---
    "ctx.let-annotation": ("let annotation", "let の型注釈"),
    "ctx.var-annotation": ("var annotation", "var の型注釈"),
    "ctx.list-element": ("list element", "リストの要素"),
    "ctx.unary-minus": ("unary -", "単項 -"),
    "ctx.unary-plus": ("unary +", "単項 +"),
    "ctx.unary-not": ("unary !", "単項 !"),
    "ctx.if-condition": ("if condition", "if の条件"),
    "ctx.elif-condition": ("elif condition", "elif の条件"),
    "ctx.while-condition": ("while condition", "while の条件"),
    "ctx.match-guard": ("match guard", "match のガード"),
    "ctx.branch": ("branch", "分岐"),
    "ctx.assignment": ("assignment", "代入"),
    "ctx.compound-assignment": ("compound assignment `{op}`", "複合代入 `{op}`"),
    "ctx.lambda-body": ("lambda body", "ラムダ本体"),
    "ctx.literal-pattern": ("literal pattern", "リテラルパターン"),
    "ctx.typed-pattern": ("typed pattern", "型付きパターン"),
    "ctx.return-type-of": ("return type of {name}", "{name} の戻り値型"),
    "ctx.parameter": ("parameter {name}", "引数 {name}"),
    "ctx.type-parameter": ("type parameter {name}", "型パラメータ {name}"),
    "label.condition-must-be-bool": ("condition must be Bool", "条件は Bool でなければならない"),
    "typ.expected-numeric": (
        "{context}: expected numeric type, got {type}",
        "{context}: 数値型が必要ですが、{type} が見つかりました",
    ),
    "typ.cannot-compare": ("{context}: cannot compare {left} and {right}", "{context}: {left} と {right} は比較できません"),
    "typ.branch-mismatch": ("branch type mismatch: {current} vs {other}", "分岐の型が一致しません: {current} と {other}"),
    "typ.fn-param-count": (
        "expected {expected} function parameters, got {actual}",
        "関数の引数は {expected} 個のはずですが、{actual} 個です",
    ),
    "typ.expected-value-type": (
        "expected value type, got function type {type}",
        "値の型が必要ですが、関数型 {type} が見つかりました",
    ),
    "typ.annotation-required": ("{label} requires a type annotation in v0.1", "v0.1 では {label} に型注釈が必要です"),
    "typ.nullable-fn": (
        "function type cannot be nullable in v0.1: {type}",
        "v0.1 では関数型を nullable にはできません: {type}",
    ),
    "typ.safe-nav-receiver": (
        "?. expects a nullable receiver, got {type}",
        "?. の左辺は nullable でなければなりませんが、{type} でした",
    ),
    "typ.null-coalesce-left": (
        "?? expects a nullable left operand, got {type}",
        "?? の左辺は nullable でなければなりませんが、{type} でした",
    ),
    "label.not-nullable": ("this expression is not nullable", "この式は nullable ではない"),
    # --- typechecker: calls ---
    "typ.not-callable": ("value is not callable: {type}", "呼び出せない値です: {type}"),
    "label.not-callable": ("this value is not callable", "この値は呼び出せない"),
    "typ.arity-most": ("expected at most {max} arguments, got {got}", "引数は最大 {max} 個ですが、{got} 個渡されました"),
    "typ.arity-exact": ("expected {expected} arguments, got {got}", "引数は {expected} 個のはずですが、{got} 個です"),
    "label.wrong-arg-count": ("wrong number of arguments", "引数の個数が違う"),
    "typ.named-arg": (
        "named arguments are not supported here: {name}",
        "ここでは名前付き引数を使えません: {name}",
    ),
    "label.named-arg": ("pass this argument positionally", "位置引数として渡す"),
    "hint.positional-only": (
        "functions and ADT constructors take positional arguments; only records are built with `field = value`",
        "関数と ADT のコンストラクタは位置引数で呼びます。`フィールド = 値` で構築できるのはレコードだけです",
    ),
    "typ.lambda-params": (
        "lambda takes {got} parameters, but expected type has {expected}",
        "ラムダの引数は {got} 個ですが、期待される型では {expected} 個です",
    ),
    "label.lambda-params": ("too many lambda parameters", "ラムダの引数が多すぎる"),
    # --- typechecker: match ---
    "typ.non-exhaustive": ("non-exhaustive match: missing case {witness}", "網羅的でない match: {witness} のケースがありません"),
    "label.non-exhaustive": ("pattern {witness} is not covered", "パターン {witness} がカバーされていない"),
    "hint.add-case": (
        "add a case for {witness}, or a wildcard case `| _ -> ...`",
        "{witness} のケースを追加するか、ワイルドカードケース `| _ -> ...` を追加してください",
    ),
    "hint.guarded-cases": (
        "guarded cases do not count toward exhaustiveness",
        "ガード付きケースは網羅性の判定に数えられません",
    ),
    "typ.unreachable-case": ("unreachable match case: {pattern}", "到達しない match ケース: {pattern}"),
    "label.unreachable-case": ("this case can never match", "このケースには決して到達しない"),
    "hint.unreachable-case": (
        "remove this case, or move it before the cases that cover it",
        "このケースを削除するか、これをカバーしているケースより前に移動してください",
    ),
    "typ.refutable-pattern": (
        "refutable pattern in {context} binding: {pattern}",
        "{context} の束縛に反駁可能パターンは使えません: {pattern}",
    ),
    "label.refutable-pattern": ("this pattern can fail to match", "このパターンはマッチに失敗し得る"),
    "hint.refutable-uncovered": ("the pattern does not cover {witness}", "このパターンは {witness} をカバーしていません"),
    "hint.refutable-use-match": (
        "use `match` to handle all cases of {type}",
        "`match` を使って {type} の全ケースを場合分けしてください",
    ),
    "typ.ctor-pattern-arity": (
        "constructor pattern {name} expects {expected} fields, got {got}",
        "コンストラクタパターン {name} のフィールドは {expected} 個ですが、{got} 個です",
    ),
    "typ.tuple-pattern": ("tuple pattern cannot match {type}", "タプルパターンは {type} にはマッチできません"),
    # --- typechecker: inference / declarations ---
    "typ.recursive-return-type": (
        "recursive function requires a return type annotation: {name}",
        "再帰関数には戻り値型の注釈が必要です: {name}",
    ),
    "label.recursive-return-type": (
        "the function calls itself before its type is known",
        "型が確定する前に関数が自分自身を呼んでいる",
    ),
    "hint.recursive-return-type": (
        "add a return type, e.g. `def {name}(...): T = ...`",
        "戻り値型を追加してください。例: `def {name}(...): T = ...`",
    ),
    "typ.cannot-infer-param": ("cannot infer type of parameter {name}", "引数 {name} の型を推論できません"),
    "label.param-falls-back": ("parameter type falls back to Any", "引数の型が Any にフォールバックする"),
    "hint.annotate-param": (
        "add a type annotation, e.g. `fn {name}: Int -> ...`",
        "型注釈を追加してください。例: `fn {name}: Int -> ...`",
    ),
    "typ.for-iterable": ("for iterable must be List, got {type}", "for の対象は List でなければなりませんが、{type} でした"),
    "label.for-iterable": ("iterable must be List[T]", "走査対象は List[T] でなければならない"),
    "typ.assign-to-immutable": (
        "cannot assign to `{name}`: it is bound with `let` and is immutable",
        "`{name}` には代入できません: `let` の束縛は不変です",
    ),
    "label.not-assignable": ("this binding cannot be assigned to", "この束縛には代入できない"),
    "hint.declare-with-var": (
        "declare it with `var {name} = ...` if it has to change",
        "書き換えるなら `var {name} = ...` で宣言してください",
    ),
    "run.assign-to-immutable": (
        "cannot assign to `{name}`: it is bound with `let` and is immutable",
        "`{name}` には代入できません: `let` の束縛は不変です",
    ),
    "typ.only-name-assign": (
        "only name assignment is supported by the type checker",
        "型チェッカは名前への代入だけをサポートしています",
    ),
    # --- typechecker: records ---
    "rec.duplicate-field": ("duplicate record field: {field}", "レコードフィールドの重複宣言: {field}"),
    "label.duplicate-field": ("field is declared more than once", "フィールドが複数回宣言されている"),
    "rec.unknown-field": ("unknown record field: {record}.{field}", "存在しないレコードフィールド: {record}.{field}"),
    "label.unknown-field": ("field is not declared by this record", "このレコードにそのフィールドは宣言されていない"),
    "rec.missing-field": (
        "missing record field for {record}: {field}",
        "レコード {record} のフィールドが不足しています: {field}",
    ),
    "label.missing-field": ("record construction is missing a required field", "必要なフィールドが与えられていない"),
    "rec.duplicate-init": ("duplicate record initializer field: {field}", "初期化でフィールドが二重に指定されています: {field}"),
    "label.duplicate-init": ("field is initialized more than once", "フィールドが複数回初期化されている"),
    "rec.unexpected-field": (
        "unexpected record field for {record}: {field}",
        "レコード {record} に宣言されていないフィールドです: {field}",
    ),
    "label.unexpected-field": ("this field is not declared by the record", "このフィールドはレコードに宣言されていない"),
    "rec.named-fields": ("{record} requires named record fields", "{record} の構築には名前付きフィールドが必要です"),
    "label.named-fields": ("use field = value", "フィールド = 値 の形で書く"),
    # --- typechecker/evaluator: unsupported (v0.1 gaps) ---
    "typ.unsupported-declaration": ("unsupported declaration: {kind}", "サポートされていない宣言です: {kind}"),
    "typ.unsupported-expression": ("unsupported expression: {kind}", "サポートされていない式です: {kind}"),
    "typ.unsupported-member": (
        "unsupported member access on {type}: {name}",
        "{type} へのメンバアクセスはサポートされていません: {name}",
    ),
    "typ.unsupported-binary-op": ("unsupported binary operator: {op}", "サポートされていない二項演算子です: {op}"),
    "typ.unsupported-pattern": ("unsupported pattern: {kind}", "サポートされていないパターンです: {kind}"),
    "typ.unsupported-type-syntax": ("unsupported type syntax: {kind}", "サポートされていない型構文です: {kind}"),
    "typ.unsupported-generic-base": ("unsupported generic type base: {type}", "サポートされていないジェネリック型ベースです: {type}"),
    # --- evaluator (runtime) ---
    "run.recursive-thunk": (
        "recursive thunk evaluation: this value's definition depends on its own result",
        "再帰的なサンク評価: この値の定義が自分自身の結果に依存しています",
    ),
    "hint.recursive-thunk": (
        "recursive values cannot be computed; use a recursive function (`def`) instead, or break the reference cycle",
        "再帰的な値は計算できません。再帰関数 (`def`) として書くか、参照の循環を断ち切ってください",
    ),
    "run.division-by-zero": ("division by zero", "ゼロ除算です"),
    "hint.division-by-zero": (
        "the right operand of `{op}` evaluated to 0",
        "`{op}` の右オペランドが 0 に評価されました",
    ),
    "run.undefined-variable": ("undefined variable: {name}", "未定義の変数: {name}"),
    "run.crash-evaluated": ("crash() was evaluated", "crash() が評価されました"),
    "run.expects": ("{func} expects {expected}, got {got}", "{func} には {expected} を渡す必要がありますが、{got} でした"),
    "run.expects-lists": ("{func} expects Lists", "{func} には List を渡す必要があります"),
    # Operand checks in the evaluator (issue #94). Only reachable when the type
    # check was skipped (`lune --eval`); the wording follows typ.expected-numeric.
    "run.unary-numeric": (
        "unary `{op}` needs an Int or Double operand, got {got}",
        "単項 `{op}` の被演算子は Int か Double でなければなりませんが、{got} でした",
    ),
    "run.binary-numeric": (
        "`{op}` needs Int or Double operands, got {left} and {right}",
        "`{op}` の被演算子は Int か Double でなければなりませんが、{left} と {right} でした",
    ),
    "run.binary-plus": (
        "`{op}` needs two Int, two Double or two String operands, got {left} and {right}",
        "`{op}` の被演算子は Int 同士・Double 同士・String 同士のいずれかでなければなりませんが、{left} と {right} でした",
    ),
    "run.binary-mixed": (
        "`{op}`: operands must have the same type, got {left} and {right}",
        "`{op}`: 両辺の型は同じでなければなりませんが、{left} と {right} でした",
    ),
    "run.expected-bool": ("{context}: expected Bool, got {got}", "{context}: Bool が必要ですが、{got} でした"),
    "ctx.operand-of": ("operand of `{op}`", "`{op}` の被演算子"),
    "ctx.predicate-of": ("predicate passed to {func}", "{func} に渡した述語の結果"),
    "hint.check-first": (
        "`lune --check` reports this before the program runs; `--eval` skips the type check",
        "`lune --check` なら実行前にこの誤りを報告します（`--eval` は型検査を飛ばします）",
    ),
    "run.not-callable": ("value is not callable: {value}", "呼び出せない値です: {value}"),
    "run.non-exhaustive": ("non-exhaustive match for value: {value}", "値がどの match ケースにも一致しません: {value}"),
    "run.let-pattern": ("let pattern did not match", "let のパターンがマッチしませんでした"),
    "run.for-iterable": ("for iterable must be List, got {got}", "for の対象は List でなければなりませんが、{got} でした"),
    "run.for-pattern": ("for pattern did not match: {value}", "for のパターンがマッチしませんでした: {value}"),
    "run.arity-fn": (
        "{func} expects at most {max} arguments, got {got}",
        "{func} の引数は最大 {max} 個ですが、{got} 個渡されました",
    ),
    "run.arity-ctor-more": (
        "{ctor} expects at most {max} more arguments, got {got}",
        "{ctor} に渡せる残りの引数は最大 {max} 個ですが、{got} 個渡されました",
    ),
    "run.named-fields": ("{ctor} requires named record fields", "{ctor} の構築には名前付きフィールドが必要です"),
    "run.named-arg": (
        "named arguments are not supported here: {name}",
        "ここでは名前付き引数を使えません: {name}",
    ),
    "run.unexpected-record-field": (
        "unexpected record field for {ctor}: {field}",
        "レコード {ctor} に宣言されていないフィールドです: {field}",
    ),
    "run.duplicate-init": ("duplicate record initializer field: {field}", "初期化でフィールドが二重に指定されています: {field}"),
    "run.missing-record-field": (
        "missing record field for {ctor}: {field}",
        "レコード {ctor} のフィールドが不足しています: {field}",
    ),
    "run.unknown-record-field": ("unknown record field: {record}.{field}", "存在しないレコードフィールド: {record}.{field}"),
    "run.unsupported-declaration": ("unsupported declaration: {kind}", "サポートされていない宣言です: {kind}"),
    "run.unsupported-expression": ("unsupported expression: {kind}", "サポートされていない式です: {kind}"),
    "run.unsupported-pattern": ("unsupported pattern: {kind}", "サポートされていないパターンです: {kind}"),
    "run.unsupported-binary-op": ("unsupported binary operator: {op}", "サポートされていない二項演算子です: {op}"),
    "run.unsupported-unary-op": ("unsupported unary operator: {op}", "サポートされていない単項演算子です: {op}"),
    "run.unsupported-member": (
        "unsupported member access: {receiver}.{name}",
        "サポートされていないメンバアクセスです: {receiver}.{name}",
    ),
    "run.data-field-access": (
        "data field access is not implemented yet; use match",
        "データ型のフィールドアクセスは未実装です。match を使ってください",
    ),
    "run.only-var-assign": ("only variable assignment is implemented", "代入は変数に対してのみ実装されています"),
    # --- renderer ---
    "diag.explain-footer": (
        "run `lune explain {code}` for a detailed explanation",
        "詳しくは `lune explain {code} --lang ja` を実行してください",
    ),
}
