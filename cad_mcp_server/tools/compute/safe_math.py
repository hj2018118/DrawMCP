"""表达式求值：只认算术与白名单函数，其余形状一律拒并点名。

为什么要有这个文件夹：真机上让模型照 500 个块的 `bounds` 自己算中心坐标，它交回来的是
**固定步长的等差数列**（每步 Δx≈−5.21、Δy≈+4.98，0/50 命中，中位偏 161 个单位）。
语言模型不擅长几百对浮点数的重复算术——那就给它一个确定性的地方算。

安全边界（都是硬拒，不猜）：
- 只允许 数字常量、命名变量、`+ - * / // % **`、一元 `+ -`、括号、白名单函数调用；
- 属性访问、下标、推导式、lambda、条件表达式、字典/集合、字符串一律拒；
- 未知变量拒，并把**这一行/这次到底有哪些名字可用**原样列出来（凭记忆编标识符是它的常态）；
- 结果必须是有限实数；`**` 的指数与底数幅度设上限，免得一个表达式把进程算死。
"""

from __future__ import annotations

import ast
import math
from typing import Any

# 函数名 → 实现。只放纯数学的，不放任何能碰外部世界的东西
FUNCS: dict[str, Any] = {
    "abs": abs,
    "min": min,
    "max": max,
    "round": lambda value, ndigits=0: _safe_round(value, ndigits),
    "sqrt": math.sqrt,
    "hypot": math.hypot,
    "floor": math.floor,
    "ceil": math.ceil,
    "pow": math.pow,
    "log": math.log,
    "log10": math.log10,
    "exp": math.exp,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "atan": math.atan,
    "atan2": math.atan2,
    "degrees": math.degrees,
    "radians": math.radians,
}

CONSTS: dict[str, float] = {"pi": math.pi, "e": math.e}

MAX_EXPRESSION_CHARS = 500
MAX_POW_OPERAND = 1_000.0


class CalcError(ValueError):
    """一次求值失败：message 是人话，details 给机器读的那一份。"""

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


# 位运算/矩阵乘这些也是 BinOp，但它们不是算术：文案要报出模型真写的那个符号，
# 报「BinOp」它改不了（真机 T32 第四轮就卡在这句话上原地重试）
_BITWISE = {ast.BitXor: "^", ast.BitOr: "|", ast.BitAnd: "&",
            ast.LShift: "<<", ast.RShift: ">>", ast.MatMult: "@"}


def _safe_round(value: Any, ndigits: Any = 0) -> float:
    """round 的第二位是个数，不是数：字面量在这里已被统一成 float，直接传给内建 round 会抛裸 TypeError。"""

    n = float(ndigits)
    if abs(n - round(n)) > 1e-9:
        raise CalcError("round 的第二位要写成整数（要保留几位就写几，如 round(1.2345, 2)）",
                        details={"ndigits": ndigits})
    return round(float(value), int(n))


def _reject(node: ast.AST, names: dict[str, Any]) -> CalcError:
    want = ", ".join(sorted(names)) if names else "（这次一个变量都没给）"
    if isinstance(node, ast.Name):
        return CalcError(
            f"表达式里的 {node.id} 不是已知的变量，也不是函数或常量；"
            f"能用的名字只有：{want}。别凭记忆编标识符",
            details={"unknown": node.id, "available": sorted(names)},
        )
    if isinstance(node, ast.Call):
        fn = node.func.id if isinstance(node.func, ast.Name) else "?"
        return CalcError(
            f"函数 {fn} 不在白名单里；能用的是：{', '.join(sorted(FUNCS))}",
            details={"unknown_function": fn, "allowed": sorted(FUNCS)},
        )
    kind = type(node).__name__
    return CalcError(
        f"表达式不支持 {kind}（属性、下标、推导式、条件表达式、字符串这些一律不认）；"
        "只认数字、上面列出的变量名、+ - * / // % **、括号和白名单函数",
        details={"node": kind},
    )


def _num(value: Any, node: ast.AST) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise CalcError("表达式的值必须是数字，算出来却是非数字", details={"got": str(value)[:60]})
    f = float(value)
    if math.isnan(f) or math.isinf(f):
        raise CalcError("表达式算出来是 nan/inf（多半是除以 0 或开负数的方根）", details={"got": str(f)})
    return f


def _eval(node: ast.AST, names: dict[str, Any]) -> float:
    if isinstance(node, ast.Expression):
        return _eval(node.body, names)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            raise _reject(node, names)
        return float(node.value)
    if isinstance(node, ast.Name):
        if node.id in names:
            return _num(names[node.id], node)
        if node.id in CONSTS:
            return CONSTS[node.id]
        raise _reject(node, names)
    if isinstance(node, ast.UnaryOp):
        if not isinstance(node.op, (ast.UAdd, ast.USub)):
            raise _reject(node, names)
        v = _eval(node.operand, names)
        return -v if isinstance(node.op, ast.USub) else v
    if isinstance(node, ast.BinOp):
        left = _eval(node.left, names)
        right = _eval(node.right, names)
        if isinstance(node.op, ast.Pow) and (abs(right) > MAX_POW_OPERAND or abs(left) > MAX_POW_OPERAND):
            raise CalcError("** 的底数或指数幅度太大（上限 1000），这条表达式会把进程算死",
                            details={"base": left, "exponent": right})
        ops = {
            ast.Add: lambda a, b: a + b,
            ast.Sub: lambda a, b: a - b,
            ast.Mult: lambda a, b: a * b,
            ast.Div: lambda a, b: a / b,
            ast.FloorDiv: lambda a, b: a // b,
            ast.Mod: lambda a, b: a % b,
            ast.Pow: lambda a, b: a ** b,
        }
        for typ, fn in ops.items():
            if isinstance(node.op, typ):
                try:
                    return _num(fn(left, right), node)
                except ZeroDivisionError:
                    raise CalcError("表达式里出现了除以 0", details={"left": left, "right": right}) from None
                except OverflowError:
                    raise CalcError("表达式算完溢出成了无穷大，把式子拆短一点再算",
                                    details={"left": left, "right": right}) from None
        sym = _BITWISE.get(type(node.op)) or type(node.op).__name__
        hint = "；乘方要写成 **，不是 ^" if sym == "^" else ""
        raise CalcError(f"表达式里的 {sym} 不是算术运算符，这里只认 + - * / // % **{hint}",
                        details={"operator": sym, "left": left, "right": right})
    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.func.id not in FUNCS or node.keywords:
            raise _reject(node, names)
        args = [_eval(a, names) for a in node.args]
        if not args:
            raise CalcError(f"函数 {node.func.id} 至少要一个参数", details={"function": node.func.id})
        try:
            return _num(FUNCS[node.func.id](*args), node)
        except ValueError as ex:
            # 比如 sqrt(-1)：保留数学域错误的原话，别换成一句"计算失败"
            raise CalcError(f"函数 {node.func.id} 收这组参数算不出来：{ex}",
                            details={"function": node.func.id, "args": args}) from ex
    raise _reject(node, names)


def parse_expression(expression: Any, names: dict[str, Any] | None = None) -> ast.Expression:
    """只做形状检查：长度、能否解析成**一条**算式。不求值。

    `calc.map` 先用它拦一次：一条写错的式子不该让几百行各报一遍同一个错，
    而那一句「N 行一行都没算出来」还会把模型的注意力引到 rows 上去（真机 13:5x 就是改了三轮 rows）。
    """

    text = str(expression or "").strip()
    if not text:
        raise CalcError("expression 不能为空", details={"available": sorted(names or {})})
    if len(text) > MAX_EXPRESSION_CHARS:
        raise CalcError(f"expression 太长了（{len(text)} 字符，上限 {MAX_EXPRESSION_CHARS}）",
                        details={"chars": len(text)})
    try:
        return ast.parse(text, mode="eval")
    except SyntaxError as ex:
        # 真机 13:5x：模型把两条算式用分号塞进一个 expression。文案只说「不合法」，
        # 它以为是自己 rows 写错了——文案必须点名是**式子**，并说清这里一次只认一条
        multi = ""
        if any(sep in text for sep in (";", "\n", ",")):
            multi = ("；这里像是把几条算式写在了一起（分号、换行、逗号都不支持）——"
                     "一条 expression 只算一个值，要两个值就分两次调用")
        raise CalcError(f"expression 不是合法的算术式：{ex.msg}（第 {ex.lineno} 行第 {ex.offset} 列），"
                        f"写的是「{text[:80]}」{multi}",
                        details={"expression": text, "syntax_error": ex.msg}) from ex


def evaluate(expression: Any, names: dict[str, Any]) -> float:
    """把一条表达式在给定变量上算成数字。失败一律抛 CalcError，不返回 None。"""

    tree = parse_expression(expression, names)
    return _eval(tree, dict(names or {}))
