# Temporary probe: compare LocalPythonExecutor with CPython on ordinary code.
from textwrap import dedent

import pytest

from smolagents.local_python_executor import BASE_PYTHON_TOOLS, evaluate_python_code


SNIPPETS = {
    "walrus_in_comp": "result = [y for x in range(4) if (y := x * 2) > 2]",
    "walrus_leaks_from_comp": "[(t := x) for x in range(3)]\nresult = t",
    "nonlocal": dedent("""
        def outer():
            n = 0
            def inc():
                nonlocal n
                n += 1
            inc(); inc()
            return n
        result = outer()
    """),
    "global": dedent("""
        g = 1
        def f():
            global g
            g = 5
        f()
        result = g
    """),
    "closure_late_binding": "fs = [lambda: i for i in range(3)]\nresult = [f() for f in fs]",
    "closure_default_binding": "fs = [lambda i=i: i for i in range(3)]\nresult = [f() for f in fs]",
    "closure_sees_later_assignment": dedent("""
        def make():
            def get():
                return v
            v = 10
            return get
        result = make()()
    """),
    "closure_rebinding_after_def": dedent("""
        x = 1
        def f():
            return x
        x = 2
        result = f()
    """),
    "try_finally_return": dedent("""
        def f():
            try:
                return 1
            finally:
                return 2
        result = f()
    """),
    "finally_runs_on_return": dedent("""
        log = []
        def f():
            try:
                return 1
            finally:
                log.append("fin")
        r = f()
        result = (r, log)
    """),
    "for_else": dedent("""
        out = []
        for i in range(3):
            pass
        else:
            out.append("else")
        for i in range(3):
            break
        else:
            out.append("no")
        result = out
    """),
    "while_else": dedent("""
        i = 0
        out = []
        while i < 2:
            i += 1
        else:
            out.append("else")
        result = out
    """),
    "try_else": dedent("""
        out = []
        try:
            out.append(1)
        except Exception:
            out.append(2)
        else:
            out.append(3)
        finally:
            out.append(4)
        result = out
    """),
    "star_unpack": "a, *b, c = [1, 2, 3, 4, 5]\nresult = (a, b, c)",
    "nested_unpack": "(a, b), c = (1, 2), 3\nresult = (a, b, c)",
    "swap": "a, b = 1, 2\na, b = b, a\nresult = (a, b)",
    "chained_cmp": "result = [1 < 2 < 3, 1 < 3 < 2, 3 > 2 == 2]",
    "chained_cmp_eval_once": dedent("""
        calls = []
        def f():
            calls.append(1)
            return 2
        r = 1 < f() < 3
        result = (r, len(calls))
    """),
    "dict_unpack": "a = {'x': 1}\nresult = {**a, 'y': 2, **{'x': 3}}",
    "list_star": "result = [*range(3), *'ab']",
    "slice_assign": "l = [0, 1, 2, 3, 4]\nl[1:3] = ['a', 'b', 'c']\nresult = l",
    "slice_step_assign": "l = list(range(6))\nl[::2] = [9, 9, 9]\nresult = l",
    "del_slice": "l = list(range(6))\ndel l[1:4]\nresult = l",
    "aug_subscript": "d = {'a': [1]}\nd['a'] += [2]\nresult = d",
    "aug_attr": dedent("""
        class C:
            def __init__(self):
                self.n = 1
        c = C()
        c.n += 5
        result = c.n
    """),
    "aug_subscript_eval_once": dedent("""
        calls = []
        def k():
            calls.append(1)
            return 0
        l = [1]
        l[k()] += 1
        result = (l, len(calls))
    """),
    "class_attr_and_super": dedent("""
        class A:
            x = 1
            def who(self):
                return "A"
        class B(A):
            def who(self):
                return "B" + super().who()
        result = (B().who(), B.x)
    """),
    "classmethod_staticmethod": dedent("""
        class C:
            n = 3
            @classmethod
            def cm(cls):
                return cls.n
            @staticmethod
            def sm(a):
                return a * 2
        result = (C.cm(), C.sm(4), C().cm())
    """),
    "property": dedent("""
        class C:
            def __init__(self):
                self._v = 2
            @property
            def v(self):
                return self._v * 10
        result = C().v
    """),
    "dunder_methods": dedent("""
        class V:
            def __init__(self, x):
                self.x = x
            def __add__(self, o):
                return V(self.x + o.x)
            def __eq__(self, o):
                return self.x == o.x
            def __len__(self):
                return self.x
        result = (V(1) + V(2) == V(3), len(V(4)))
    """),
    "exception_chaining": dedent("""
        try:
            try:
                raise ValueError("a")
            except ValueError as e:
                raise KeyError("b") from e
        except KeyError as k:
            result = type(k.__cause__).__name__
    """),
    "exception_var_cleared": dedent("""
        try:
            raise ValueError("x")
        except ValueError as e:
            pass
        result = "e" in dir()
    """),
    "custom_exception": dedent("""
        class MyErr(Exception):
            pass
        try:
            raise MyErr("m")
        except MyErr as e:
            result = str(e)
    """),
    "with_suppress": dedent("""
        class S:
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return True
        with S():
            raise ValueError
        result = "ok"
    """),
    "with_as_value": dedent("""
        class S:
            def __enter__(self):
                return 42
            def __exit__(self, *a):
                return False
        with S() as v:
            pass
        result = v
    """),
    "match_basic": dedent("""
        def f(x):
            match x:
                case [a, b]:
                    return a + b
                case {"k": v}:
                    return v
                case int() if x > 5:
                    return "big"
                case _:
                    return "other"
        result = [f([1, 2]), f({"k": 9}), f(7), f(1)]
    """),
    "recursion": dedent("""
        def fact(n):
            return 1 if n <= 1 else n * fact(n - 1)
        result = fact(10)
    """),
    "kwargs_star": dedent("""
        def f(a, *args, b=2, **kw):
            return (a, args, b, kw)
        result = f(1, 2, 3, b=4, c=5)
    """),
    "posonly_kwonly": dedent("""
        def f(a, /, b, *, c):
            return a + b + c
        result = f(1, b=2, c=3)
    """),
    "default_mutable": dedent("""
        def f(x, acc=[]):
            acc.append(x)
            return acc
        f(1)
        result = f(2)
    """),
    "generator_function": dedent("""
        def gen(n):
            for i in range(n):
                yield i * i
        result = list(gen(4))
    """),
    "generator_return_and_yield_from": dedent("""
        def inner():
            yield 1
            yield 2
        def outer():
            yield from inner()
            yield 3
        result = list(outer())
    """),
    "fstring_format": "x = 3.14159\nresult = [f'{x:.2f}', f'{x!r}', f'{42:>5}', f'{\"a\"=}']",
    "fstring_nested": "w = 6\nresult = f'{3.14159:{w}.2f}'",
    "string_format_methods": "result = ['{:,}'.format(1234567), '%05.1f' % 3.14159, '{0}{1}{0}'.format('a', 'b')]",
    "int_ops": "result = [-7 // 2, -7 % 2, 2 ** -1, divmod(-7, 2), 7 // -2]",
    "bool_ops_return_value": "result = [0 or 'x', '' and 1, None or [] or 5, 1 and 2]",
    "ternary": "result = ['a' if x % 2 else 'b' for x in range(3)]",
    "sorted_key_lambda": "result = sorted(['bb', 'a', 'ccc'], key=lambda s: -len(s))",
    "nested_functions_shadow": dedent("""
        x = 'global'
        def f():
            x = 'local'
            def g():
                return x
            return g()
        result = (f(), x)
    """),
    "unbound_local": dedent("""
        x = 1
        def f():
            try:
                y = x
                x = 2
                return y
            except UnboundLocalError:
                return 'unbound'
        result = f()
    """),
    "dict_comp_from_zip": "result = {k: v for k, v in zip('abc', range(3))}",
    "set_ops": "a = {1, 2, 3}\nb = {2, 3, 4}\nresult = (a & b, a | b, a - b, a ^ b)",
    "in_operator_generator": "result = 3 in (x for x in range(5))",
    "is_not": "a = [1]\nb = a\nresult = (a is b, a is not [1], None is None)",
    "lambda_closure_over_loop_in_func": dedent("""
        def make():
            out = []
            for i in range(3):
                out.append(lambda: i)
            return [f() for f in out]
        result = make()
    """),
    "assert_message": dedent("""
        try:
            assert 1 == 2, "nope"
        except AssertionError as e:
            result = str(e)
    """),
    "multiple_assign_targets": "a = b = [1]\na.append(2)\nresult = b",
    "annotated_assign": "x: int = 5\ny: list\nresult = x",
    "starred_call": "def f(*a, **k):\n    return a, k\nresult = f(*[1, 2], **{'z': 3})",
    "comprehension_in_class_body": dedent("""
        class C:
            vals = [i * 2 for i in range(3)]
        result = C.vals
    """),
    "getattr_default": "class C:\n    pass\nresult = getattr(C(), 'missing', 'dflt')",
    "enumerate_start": "result = list(enumerate('ab', start=1))",
    "zip_strict": dedent("""
        try:
            list(zip([1, 2], [1], strict=True))
            result = 'no error'
        except ValueError:
            result = 'ValueError'
    """),
    "while_break_continue": dedent("""
        i = 0
        out = []
        while True:
            i += 1
            if i % 2:
                continue
            if i > 6:
                break
            out.append(i)
        result = out
    """),
    "nested_break_inner_only": dedent("""
        out = []
        for i in range(3):
            for j in range(3):
                if j == 1:
                    break
                out.append((i, j))
        result = out
    """),
    "return_in_loop_in_try": dedent("""
        def f():
            for i in range(5):
                try:
                    if i == 2:
                        return i
                finally:
                    pass
            return -1
        result = f()
    """),
    "continue_in_try_finally": dedent("""
        out = []
        for i in range(3):
            try:
                if i == 1:
                    continue
                out.append(i)
            finally:
                out.append('f')
        result = out
    """),
    "break_in_try_finally": dedent("""
        out = []
        for i in range(3):
            try:
                if i == 1:
                    break
            finally:
                out.append(i)
        result = out
    """),
    "raise_in_finally_overrides": dedent("""
        try:
            try:
                raise ValueError
            finally:
                raise KeyError
        except KeyError:
            result = 'KeyError'
        except ValueError:
            result = 'ValueError'
    """),
    "except_tuple": dedent("""
        try:
            raise KeyError
        except (ValueError, KeyError):
            result = 'caught'
    """),
    "bare_raise_reraises": dedent("""
        try:
            try:
                raise ValueError('v')
            except ValueError:
                raise
        except ValueError as e:
            result = str(e)
    """),
    "isinstance_tuple": "result = [isinstance(1, (str, int)), isinstance(True, int)]",
    "dict_methods": "d = {'a': 1}\nd.setdefault('b', []).append(2)\nresult = (d, d.get('z', 0), d.pop('a'))",
    "list_sort_inplace_returns_none": "l = [3, 1, 2]\nr = l.sort()\nresult = (r, l)",
    "tuple_single": "result = (1,) + (2,)",
    "string_multiply_and_join": "result = '-'.join(['ab'] * 3)",
    "nested_comprehension_closure_over_outer": dedent("""
        def f(n):
            return [[i * n for i in range(2)] for _ in range(2)]
        result = f(3)
    """),
    "lambda_in_comp_captures_comp_var_late": "result = [g() for g in [lambda: x for x in range(3)]]",
    "generator_closure_over_outer_variable_late": dedent("""
        n = 1
        g = (x * n for x in range(3))
        n = 10
        result = list(g)
    """),
    "default_arg_evaluated_once": dedent("""
        counter = [0]
        def d():
            counter[0] += 1
            return counter[0]
        def f(x=d()):
            return x
        result = (f(), f(), counter[0])
    """),
    "function_attribute": "def f():\n    pass\nf.tag = 3\nresult = f.tag",
    "name_dunder": "def f():\n    pass\nresult = f.__name__",
    "class_instance_counter": dedent("""
        class C:
            count = 0
            def __init__(self):
                C.count += 1
        C(); C()
        result = C.count
    """),
    "inheritance_init_super": dedent("""
        class A:
            def __init__(self, x):
                self.x = x
        class B(A):
            def __init__(self, x, y):
                super().__init__(x)
                self.y = y
        b = B(1, 2)
        result = (b.x, b.y)
    """),
    "dataclass_like_repr": dedent("""
        class P:
            def __init__(self, a):
                self.a = a
            def __repr__(self):
                return f"P({self.a})"
        result = repr([P(1)])
    """),
    "iter_protocol": dedent("""
        class R:
            def __init__(self, n):
                self.n = n
            def __iter__(self):
                self.i = 0
                return self
            def __next__(self):
                if self.i >= self.n:
                    raise StopIteration
                self.i += 1
                return self.i
        result = list(R(3))
    """),
    "getitem_protocol": dedent("""
        class G:
            def __getitem__(self, i):
                if i >= 3:
                    raise IndexError
                return i * 10
        result = list(G())
    """),
    "contains_protocol": dedent("""
        class C:
            def __contains__(self, x):
                return x == 5
        result = (5 in C(), 4 in C(), 4 not in C())
    """),
    "bool_protocol": dedent("""
        class Z:
            def __bool__(self):
                return False
        result = 'yes' if Z() else 'no'
    """),
    "call_protocol": dedent("""
        class Add:
            def __init__(self, n):
                self.n = n
            def __call__(self, x):
                return x + self.n
        result = list(map(Add(2), [1, 2]))
    """),
    "hash_eq_in_dict": dedent("""
        class K:
            def __init__(self, v):
                self.v = v
            def __hash__(self):
                return hash(self.v)
            def __eq__(self, o):
                return self.v == o.v
        d = {K(1): 'a'}
        result = d[K(1)]
    """),
    "lt_for_sorting": dedent("""
        class N:
            def __init__(self, v):
                self.v = v
            def __lt__(self, o):
                return self.v < o.v
        result = [n.v for n in sorted([N(3), N(1), N(2)])]
    """),
    "exception_in_generator_propagates": dedent("""
        def g():
            yield 1
            raise ValueError('in gen')
        try:
            list(g())
            result = 'none'
        except ValueError as e:
            result = str(e)
    """),
    "nested_function_recursion_closure": dedent("""
        def outer():
            def fib(n):
                return n if n < 2 else fib(n - 1) + fib(n - 2)
            return fib(10)
        result = outer()
    """),
    "mutual_recursion": dedent("""
        def is_even(n):
            return True if n == 0 else is_odd(n - 1)
        def is_odd(n):
            return False if n == 0 else is_even(n - 1)
        result = (is_even(10), is_odd(7))
    """),
    "max_min_key_default": "result = (max([], default=0), min(['bb', 'a'], key=len), max(3, 7, 5))",
    "dict_iteration_order_and_items": "d = {'b': 1, 'a': 2}\nresult = [k for k, v in d.items()]",
    "str_methods": "s = ' Hello World '\nresult = (s.strip().lower(), s.split(), s.count('o'), s.replace('o', '0', 1))",
    "bytes_ops": "b = 'hé'.encode('utf-8')\nresult = (len(b), b.decode('utf-8'))",
    "complex_slicing": "s = 'abcdef'\nresult = (s[::-1], s[-2:], s[1:-1:2], s[10:])",
    "negative_index_assign": "l = [1, 2, 3]\nl[-1] = 9\nresult = l",
    "tuple_unpack_in_for": "result = [a * b for a, b in [(1, 2), (3, 4)]]",
    "star_in_for_target": "result = [rest for first, *rest in [(1, 2, 3), (4, 5)]]",
    "nested_star_assign_dict_values": "d = {'a': 1, 'b': 2}\nx, y = d.values()\nresult = x + y",
    "global_in_nested_function_reads_module": dedent("""
        total = 0
        def add(n):
            global total
            total += n
        for i in range(4):
            add(i)
        result = total
    """),
    "nonlocal_in_closure_counter": dedent("""
        def counter():
            c = 0
            def step():
                nonlocal c
                c += 1
                return c
            return step
        s = counter()
        s(); s()
        result = s()
    """),
    "two_closures_share_cell": dedent("""
        def make():
            v = 0
            def inc():
                nonlocal v
                v += 1
            def get():
                return v
            return inc, get
        inc, get = make()
        inc(); inc()
        result = get()
    """),
    "class_method_modifies_instance_list": dedent("""
        class Stack:
            def __init__(self):
                self.items = []
            def push(self, x):
                self.items.append(x)
                return self
        s = Stack().push(1).push(2)
        result = s.items
    """),
    "class_var_shared_mutable": dedent("""
        class C:
            shared = []
        a, b = C(), C()
        a.shared.append(1)
        result = b.shared
    """),
    "instance_attr_shadows_class_attr": dedent("""
        class C:
            x = 1
        c = C()
        c.x = 2
        result = (c.x, C.x)
    """),
    "staticmethod_called_on_instance": dedent("""
        class C:
            @staticmethod
            def f():
                return 'sf'
        result = C().f()
    """),
    "try_except_in_comprehension_function": dedent("""
        def safe(x):
            try:
                return 1 / x
            except ZeroDivisionError:
                return None
        result = [safe(x) for x in [1, 0, 2]]
    """),
    "nested_try_except_finally_order": dedent("""
        log = []
        try:
            try:
                log.append('t')
                raise ValueError
            except KeyError:
                log.append('k')
            finally:
                log.append('f1')
        except ValueError:
            log.append('v')
        finally:
            log.append('f2')
        result = log
    """),
}


def _cpython(code):
    ns = {}
    exec(code, ns)
    return ns["result"]


@pytest.mark.parametrize("name", list(SNIPPETS))
def test_probe(name):
    code = SNIPPETS[name]
    try:
        expected = repr(_cpython(code))
    except Exception as e:
        expected = f"CPython error {type(e).__name__}: {e}"
    state = {}
    try:
        evaluate_python_code(code, BASE_PYTHON_TOOLS, state=state)
        got = repr(state.get("result", "<no result>"))
    except Exception as e:
        got = f"error {type(e).__name__}: {str(e)[:200]}"
    print(f"PROBE {name}: expected={expected} got={got}")
    assert got == expected, f"PROBE-MISMATCH {name}: expected={expected} got={got}"
