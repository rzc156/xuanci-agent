# -*- coding: utf-8 -*-
"""LaTeX 公式的轻量排版引擎（纯标准库）。

- ``to_unicode``：把常见 LaTeX 片段转成 Unicode，用于行内公式和兜底显示。
- ``layout``：把公式排成一组绘制指令（文本 / 直线 / 折线 / 矩形），
  基线为 y=0，向左下为负。Tk 画布和 GDI 图片共用同一套结果。

支持的子集：上下标、分式、根式、希腊字母、常用运算符、大运算符（含上下限）、
\\left...\\right 定界符、\\text、\\mathrm、\\mathbf、\\mathbb、矩阵、上下划线。
无法识别的命令会退化成普通文本，不会抛异常。
"""
from __future__ import annotations

import re

# --------------------------------------------------------------------------- #
# 符号表
# --------------------------------------------------------------------------- #
GREEK = {
    "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ε",
    "varepsilon": "ε", "zeta": "ζ", "eta": "η", "theta": "θ", "vartheta": "ϑ",
    "iota": "ι", "kappa": "κ", "lambda": "λ", "mu": "μ", "nu": "ν", "xi": "ξ",
    "omicron": "ο", "pi": "π", "varpi": "ϖ", "rho": "ρ", "varrho": "ϱ",
    "sigma": "σ", "varsigma": "ς", "tau": "τ", "upsilon": "υ", "phi": "φ",
    "varphi": "ϕ", "chi": "χ", "psi": "ψ", "omega": "ω",
    "Gamma": "Γ", "Delta": "Δ", "Theta": "Θ", "Lambda": "Λ", "Xi": "Ξ",
    "Pi": "Π", "Sigma": "Σ", "Upsilon": "Υ", "Phi": "Φ", "Psi": "Ψ",
    "Omega": "Ω",
}

SYMBOLS = {
    "cdot": "·", "times": "×", "div": "÷", "pm": "±", "mp": "∓",
    "ast": "∗", "star": "⋆", "circ": "∘", "bullet": "∙",
    "le": "≤", "leq": "≤", "ge": "≥", "geq": "≥", "ne": "≠", "neq": "≠",
    "approx": "≈", "equiv": "≡", "sim": "∼", "simeq": "≃", "cong": "≅",
    "propto": "∝", "ll": "≪", "gg": "≫",
    "to": "→", "rightarrow": "→", "leftarrow": "←", "gets": "←",
    "leftrightarrow": "↔", "Rightarrow": "⇒", "Leftarrow": "⇐",
    "Leftrightarrow": "⇔", "mapsto": "↦", "uparrow": "↑", "downarrow": "↓",
    "infty": "∞", "partial": "∂", "nabla": "∇", "prime": "′",
    "in": "∈", "notin": "∉", "ni": "∋", "subset": "⊂", "subseteq": "⊆",
    "supset": "⊃", "supseteq": "⊇", "cup": "∪", "cap": "∩",
    "emptyset": "∅", "varnothing": "∅", "setminus": "∖",
    "forall": "∀", "exists": "∃", "nexists": "∄", "neg": "¬", "lnot": "¬",
    "land": "∧", "lor": "∨", "wedge": "∧", "vee": "∨",
    "oplus": "⊕", "otimes": "⊗", "perp": "⊥", "parallel": "∥", "angle": "∠",
    "degree": "°", "triangle": "△", "square": "□",
    "sum": "∑", "prod": "∏", "coprod": "∐", "int": "∫", "iint": "∬",
    "iiint": "∭", "oint": "∮", "bigcup": "⋃", "bigcap": "⋂",
    "ldots": "…", "dots": "…", "cdots": "⋯", "vdots": "⋮", "ddots": "⋱",
    "langle": "⟨", "rangle": "⟩", "lfloor": "⌊", "rfloor": "⌋",
    "lceil": "⌈", "rceil": "⌉", "lbrace": "{", "rbrace": "}",
    "|": "‖", "Vert": "‖", "vert": "|",
    "quad": "\u2003", "qquad": "\u2003\u2003", ",": "\u2009", ";": "\u2005",
    ":": "\u2005", "!": "", " ": " ", "~": " ",
}

FUNCS = {"sin", "cos", "tan", "cot", "sec", "csc", "arcsin", "arccos", "arctan",
         "sinh", "cosh", "tanh", "log", "ln", "lg", "exp", "det", "dim", "ker",
         "deg", "gcd", "hom", "arg", "mod"}

BLACKBOARD = {"R": "ℝ", "N": "ℕ", "Z": "ℤ", "Q": "ℚ", "C": "ℂ", "P": "ℙ",
              "H": "ℍ", "E": "𝔼"}

SUPER = dict(zip("0123456789+-=()niabcdefghijklmoprstuvwxyzABDEGHIJKLMNOPRTUVW",
                 "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱᵃᵇᶜᵈᵉᶠᵍʰⁱʲᵏˡᵐᵒᵖʳˢᵗᵘᵛʷˣʸᶻᴬᴮᴰᴱᴳᴴᴵᴶᴷᴸᴹᴺᴼᴾᴿᵀᵁⱽᵂ"))
SUB = dict(zip("0123456789+-=()aehijklmnoprstuvx",
               "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₕᵢⱼₖₗₘₙₒₚᵣₛₜᵤᵥₓ"))

LARGE_OPS = {"sum", "prod", "coprod", "bigcup", "bigcap", "int", "iint", "iiint", "oint"}
LIMIT_OPS = {"lim", "max", "min", "sup", "inf", "limsup", "liminf"}


# --------------------------------------------------------------------------- #
# 转 Unicode（行内公式 / 兜底）
# --------------------------------------------------------------------------- #
def _read_brace(s: str, i: int) -> tuple[str, int]:
    """s[i] 应为 '{'，返回括号内内容和结束位置。"""
    depth = 0
    start = i + 1
    while i < len(s):
        ch = s[i]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return s[start:i], i + 1
        i += 1
    return s[start:], len(s)


def _script_unicode(text: str, table: dict) -> str | None:
    out = []
    for ch in text:
        if ch in table:
            out.append(table[ch])
        elif ch == " ":
            continue
        else:
            return None
    return "".join(out) or None


def _simple_frac(a: str, b: str) -> str:
    def wrap(x: str) -> str:
        x = x.strip()
        if not x:
            return "?"
        if re.fullmatch(r"[\w\u4e00-\u9fff.]+", x) or len(x) <= 1:
            return x
        return "(" + x + ")"
    return f"{wrap(a)}/{wrap(b)}"


def to_unicode(s: str) -> str:
    """把一段 LaTeX 转成尽量好看的 Unicode 文本。"""
    if not s:
        return ""
    s = s.strip()
    out: list[str] = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if ch == "\\":
            m = re.match(r"\\([A-Za-z]+|.)", s[i:], re.S)
            if not m:
                i += 1
                continue
            name = m.group(1)
            i += m.end()
            if name in ("frac", "dfrac", "tfrac"):
                while i < n and s[i].isspace():
                    i += 1
                if i < n and s[i] == "{":
                    a, i = _read_brace(s, i)
                else:
                    a, i = (s[i] if i < n else ""), i + 1
                while i < n and s[i].isspace():
                    i += 1
                if i < n and s[i] == "{":
                    b, i = _read_brace(s, i)
                else:
                    b, i = (s[i] if i < n else ""), i + 1
                out.append(_simple_frac(to_unicode(a), to_unicode(b)))
                continue
            if name == "sqrt":
                while i < n and s[i].isspace():
                    i += 1
                idx = ""
                if i < n and s[i] == "[":
                    j = s.find("]", i)
                    if j < 0:
                        j = n - 1
                    idx = to_unicode(s[i + 1:j])
                    i = j + 1
                while i < n and s[i].isspace():
                    i += 1
                if i < n and s[i] == "{":
                    body, i = _read_brace(s, i)
                else:
                    body, i = (s[i] if i < n else ""), i + 1
                txt = to_unicode(body)
                if re.fullmatch(r"[\w.]+", txt) or len(txt) <= 1:
                    inner = txt
                else:
                    inner = "(" + txt + ")"
                prefix = ("(" + idx + ")") if idx else ""
                out.append("√" + prefix + inner)
                continue
            if name in ("text", "mathrm", "mathbf", "mathit", "textrm", "operatorname"):
                while i < n and s[i].isspace():
                    i += 1
                if i < n and s[i] == "{":
                    body, i = _read_brace(s, i)
                    out.append(body)
                continue
            if name == "mathbb":
                while i < n and s[i].isspace():
                    i += 1
                if i < n and s[i] == "{":
                    body, i = _read_brace(s, i)
                    out.append("".join(BLACKBOARD.get(c, c) for c in body))
                continue
            if name == "left" or name == "right":
                while i < n and s[i].isspace():
                    i += 1
                if i < n:
                    i += 1  # 丢弃定界符，下面字符会单独处理
                    if s[i - 1] in "([{":
                        out.append({"[": "［", "(": "（", "{": "{"}.get(s[i - 1], ""))
                    elif s[i - 1] in ")]}":
                        out.append({"]": "］", ")": "）", "}": "}"}.get(s[i - 1], ""))
                    elif s[i - 1] == "|":
                        out.append("|")
                    elif s[i - 1] == ".":
                        pass
                continue
            if name in GREEK:
                out.append(GREEK[name])
            elif name in SYMBOLS:
                out.append(SYMBOLS[name])
            elif name in FUNCS or name in LIMIT_OPS:
                out.append(name)
            else:
                out.append(name)
            continue

        if ch in "^_":
            table = SUPER if ch == "^" else SUB
            i += 1
            while i < n and s[i].isspace():
                i += 1
            if i < n and s[i] == "{":
                body, i = _read_brace(s, i)
            else:
                body, i = (s[i] if i < n else ""), i + 1
            txt = to_unicode(body)
            mapped = _script_unicode(txt, table)
            if mapped:
                out.append(mapped)
            else:
                mark = "⁽" if ch == "^" else "₍"
                out.append(f"{ch}{txt}" if len(txt) <= 1 else f"{ch}({txt})")
            continue

        if ch in "{}":
            i += 1
            continue
        if ch == "&":
            out.append("  ")
            i += 1
            continue
        if ch == "~":
            out.append(" ")
            i += 1
            continue
        out.append(ch)
        i += 1
    text = "".join(out)
    text = re.sub(r"[ \t]{2,}", " ", text).strip()
    return text


# --------------------------------------------------------------------------- #
# 词法 / 语法
# --------------------------------------------------------------------------- #
_TOKEN_RE = re.compile(r"\\([A-Za-z]+|.)|([{}^_&])|(\s+)|(.)", re.S)


def _tokenize(s: str) -> list[str]:
    tokens = []
    for m in _TOKEN_RE.finditer(s):
        if m.group(1) is not None:
            tokens.append("\\" + m.group(1))
        elif m.group(2) is not None:
            tokens.append(m.group(2))
        elif m.group(3) is not None:
            tokens.append(" ")
        else:
            tokens.append(m.group(4))
    return tokens


class _Parser:
    def __init__(self, src: str):
        self.toks = _tokenize(src)
        self.i = 0
        self.n = len(self.toks)

    # -- 基础 ---------------------------------------------------------- #
    def peek(self) -> str:
        return self.toks[self.i] if self.i < self.n else ""

    def take(self) -> str:
        tok = self.peek()
        if self.i < self.n:
            self.i += 1
        return tok

    def skip_spaces(self) -> None:
        while self.i < self.n and self.toks[self.i] == " ":
            self.i += 1

    def parse_until(self, stop: set[str]) -> list[dict]:
        nodes: list[dict] = []
        while self.i < self.n:
            tok = self.peek()
            if tok in stop:
                return nodes
            if tok == "}":
                self.i += 1
                continue
            if tok in ("^", "_"):
                self.i += 1
                arg = self.group()
                base = nodes.pop() if nodes else None
                nodes.append(self._make_script(base, tok, arg))
                continue
            node = self.atom()
            if node is not None:
                nodes.append(node)
        return nodes

    def group(self) -> list[dict]:
        self.skip_spaces()
        tok = self.peek()
        if tok == "{":
            self.i += 1
            body = self.parse_until({"}"})
            if self.peek() == "}":
                self.i += 1
            return body
        if tok in ("^", "_"):
            # 像 x^^2 这种异常写法，忽略多余符号
            self.i += 1
            return self.group()
        if tok == "":
            return []
        self.i += 1
        node = self._from_token(tok)
        return [node] if node else []

    def _make_script(self, base: dict | None, mark: str, arg: list[dict]) -> dict:
        if base is not None and base.get("k") == "script":
            if mark == "^" and not base.get("sup"):
                base["sup"] = arg
                return base
            if mark == "_" and not base.get("sub"):
                base["sub"] = arg
                return base
        node = {"k": "script", "base": base, "sup": None, "sub": None}
        if mark == "^":
            node["sup"] = arg
        else:
            node["sub"] = arg
        return node

    # -- 原子 ---------------------------------------------------------- #
    def atom(self) -> dict | None:
        tok = self.take()
        if tok == " ":
            return None
        if tok in ("{", "}", "^", "_", "&"):
            if tok == "{":
                body = self.parse_until({"}"})
                if self.peek() == "}":
                    self.i += 1
                return {"k": "group", "body": body}
            return None
        if tok == "\\\\":
            return {"k": "newline"}
        if tok.startswith("\\"):
            return self.command(tok[1:])
        return self._from_token(tok)

    def _from_token(self, tok: str) -> dict | None:
        if tok in ("+", "-", "±", "∓", "*", "×", "÷", "·"):
            return {"k": "op", "t": tok}
        if tok in ("=", "<", ">", "≤", "≥", "≠", "≈", "≡", "→", "⇒", "∈", "⊂", "⊆"):
            return {"k": "rel", "t": tok}
        if tok in (",", ";", ":"):
            return {"k": "punct", "t": tok}
        if tok in ("(", ")", "[", "]", "|"):
            return {"k": "sym", "t": tok, "style": "mr"}
        if tok.isdigit():
            return {"k": "sym", "t": tok, "style": "mr"}
        if tok.isalpha():
            style = "mi" if tok.isascii() and tok.islower() else "mr"
            return {"k": "sym", "t": tok, "style": style}
        return {"k": "sym", "t": tok, "style": "mr"}

    def command(self, name: str) -> dict | None:
        if name in ("frac", "dfrac", "tfrac"):
            return {"k": "frac", "num": self.group(), "den": self.group()}
        if name == "sqrt":
            idx = None
            self.skip_spaces()
            if self.peek() == "[":
                self.i += 1
                idx = self.parse_until({"]"})
                if self.peek() == "]":
                    self.i += 1
            return {"k": "sqrt", "idx": idx, "body": self.group()}
        if name in ("text", "textrm", "operatorname"):
            self.skip_spaces()
            raw = self._raw_group()
            return {"k": "text", "t": raw}
        if name in ("mathrm", "mathbf", "mathit", "mathsf", "mathtt"):
            style = {"mathrm": "mr", "mathbf": "mb", "mathit": "mi",
                     "mathsf": "mr", "mathtt": "mc"}.get(name, "mr")
            return {"k": "style", "style": style, "body": self.group()}
        if name == "mathbb":
            self.skip_spaces()
            raw = self._raw_group()
            return {"k": "text", "t": "".join(BLACKBOARD.get(c, c) for c in raw)}
        if name == "left":
            self.skip_spaces()
            open_d = self.take()
            body = self.parse_until({"\\right"})
            close_d = ""
            if self.peek() == "\\right":
                self.i += 1
                self.skip_spaces()
                close_d = self.take()
            return {"k": "lr", "open": _delim(open_d), "body": body,
                    "close": _delim(close_d)}
        if name == "right":
            self.skip_spaces()
            return None
        if name in ("overline", "bar", "vec", "hat", "dot", "ddot", "tilde"):
            body = self.group()
            return {"k": "overline", "body": body, "arrow": name == "vec"}
        if name == "begin":
            env = self._raw_group().strip()
            if env.endswith("matrix") or env in ("array", "cases"):
                return self._matrix(env)
            return None
        if name == "end":
            self._raw_group()
            return None
        if name in ("limits", "nolimits", "displaystyle", "textstyle", "big", "Big",
                    "bigg", "Bigg", "bigl", "bigr", "Bigl", "Bigr"):
            return None
        if name == "\\":
            return {"k": "newline"}
        if name in SPACES:
            return {"k": "space", "em": SPACES[name]}
        if name in LARGE_OPS:
            return {"k": "bigop", "t": SYMBOLS.get(name, name), "name": name}
        if name in LIMIT_OPS:
            return {"k": "limitop", "t": name}
        if name in FUNCS:
            return {"k": "func", "t": name}
        if name in GREEK:
            return {"k": "sym", "t": GREEK[name], "style": "mi" if name.islower() else "mr"}
        if name in SYMBOLS:
            t = SYMBOLS[name]
            if t in ("+", "-", "×", "·", "±", "∓"):
                return {"k": "op", "t": t}
            if t in ("=", "<", ">", "≤", "≥", "≠", "≈", "≡", "→", "⇒", "∈", "⊂", "⊆"):
                return {"k": "rel", "t": t}
            return {"k": "sym", "t": t, "style": "mr"}
        if name in BLACKBOARD:
            return {"k": "text", "t": BLACKBOARD[name]}
        return {"k": "text", "t": name}

    def _raw_group(self) -> str:
        self.skip_spaces()
        if self.peek() != "{":
            return ""
        depth = 0
        start = self.i
        while self.i < self.n:
            tok = self.toks[self.i]
            if tok == "{":
                depth += 1
            elif tok == "}":
                depth -= 1
                if depth == 0:
                    inner = self.toks[start + 1:self.i]
                    self.i += 1
                    return "".join(inner)
            self.i += 1
        return "".join(self.toks[start + 1:])

    def _matrix(self, env: str) -> dict:
        rows: list[list[list[dict]]] = []
        cells: list[list[dict]] = []
        cell: list[dict] = []
        while self.i < self.n:
            tok = self.peek()
            if tok == "\\end":
                self.i += 1
                self._raw_group()
                break
            if tok == "&":
                self.i += 1
                cells.append(cell)
                cell = []
                continue
            if tok == "\\\\":
                self.i += 1
                cells.append(cell)
                rows.append(cells)
                cells, cell = [], []
                continue
            node = self.atom()
            if node is not None and node.get("k") != "newline":
                cell.append(node)
        if cell or cells:
            cells.append(cell)
            rows.append(cells)
        return {"k": "matrix", "rows": rows, "env": env}


SPACES = {",": 0.17, ";": 0.28, ":": 0.22, "!": -0.17, " ": 0.25,
          "quad": 1.0, "qquad": 2.0}


def _delim(tok: str) -> str:
    table = {"{": "{", "}": "}", "|": "|", ".": "", "\\{": "{", "\\}": "}",
             "\\|": "‖", "\\langle": "⟨", "\\rangle": "⟩"}
    return table.get(tok, tok)


# --------------------------------------------------------------------------- #
# 排版
# --------------------------------------------------------------------------- #
class Box:
    __slots__ = ("w", "asc", "desc", "prims")

    def __init__(self, w=0.0, asc=0.0, desc=0.0, prims=None):
        self.w = float(w)
        self.asc = float(asc)
        self.desc = float(desc)
        self.prims = prims or []

    def shifted(self, dx: float, dy: float) -> "Box":
        prims = []
        for p in self.prims:
            prims.append(_shift_prim(p, dx, dy))
        return Box(self.w, self.asc, self.desc, prims)

    def h(self) -> float:
        return self.asc + self.desc


def _shift_prim(p: tuple, dx: float, dy: float) -> tuple:
    kind = p[0]
    if kind == "text":
        _, x, y, text, style, size = p
        return ("text", x + dx, y + dy, text, style, size)
    if kind == "line":
        _, x1, y1, x2, y2, w = p
        return ("line", x1 + dx, y1 + dy, x2 + dx, y2 + dy, w)
    if kind == "rect":
        _, x, y, w, h = p
        return ("rect", x + dx, y + dy, w, h)
    if kind == "poly":
        _, pts, w = p
        return ("poly", [(x + dx, y + dy) for (x, y) in pts], w)
    return p


def _hbox(boxes: list[Box]) -> Box:
    x = 0.0
    prims = []
    asc = 0.0
    desc = 0.0
    for b in boxes:
        prims.extend(_shift_prim(p, x, 0) for p in b.prims)
        x += b.w
        asc = max(asc, b.asc)
        desc = max(desc, b.desc)
    return Box(x, asc, desc, prims)


def _space_box(em: float, size: float) -> Box:
    return Box(em * size, 0, 0, [])


def _text_box(text: str, style: str, size: float, ctx) -> Box:
    w, asc, desc = ctx.measure(text, style, size)
    return Box(w, asc, desc, [("text", 0.0, 0.0, text, style, size)])


def _nodes_box(nodes: list[dict], size: float, ctx) -> Box:
    parts: list[Box] = []
    prev_kind = None
    for idx, node in enumerate(nodes):
        kind = node.get("k")
        box = _node_box(node, size, ctx)
        if box is None:
            continue
        if idx > 0:
            gap = _gap(prev_kind, kind, size)
            if gap:
                parts.append(_space_box(gap, size))
        parts.append(box)
        prev_kind = kind
    if not parts:
        return Box(0, size * 0.7, size * 0.2, [])
    return _hbox(parts)


def _gap(prev: str | None, cur: str | None, size: float) -> float:
    op = {"op"}
    rel = {"rel"}
    if prev in rel or cur in rel:
        return 0.26 * size
    if prev in op or cur in op:
        return 0.16 * size
    if prev == "punct":
        return 0.10 * size
    if prev == "bigop" or cur == "bigop":
        return 0.12 * size
    return 0.0


def _node_box(node: dict, size: float, ctx) -> Box | None:
    kind = node.get("k")
    if kind == "sym":
        return _text_box(node["t"], node.get("style", "mr"), size, ctx)
    if kind == "text":
        return _text_box(node.get("t", ""), "mr", size, ctx)
    if kind == "op":
        return _text_box(node["t"], "mr", size, ctx)
    if kind == "rel":
        return _text_box(node["t"], "mr", size, ctx)
    if kind == "punct":
        return _text_box(node["t"], "mr", size, ctx)
    if kind == "func":
        box = _text_box(node["t"], "mr", size, ctx)
        return Box(box.w + 0.06 * size, box.asc, box.desc, box.prims)
    if kind == "space":
        return _space_box(node.get("em", 0.2), size)
    if kind == "group":
        return _nodes_box(node.get("body") or [], size, ctx)
    if kind == "style":
        style = node.get("style", "mr")
        body = node.get("body") or []
        parts = []
        for child in body:
            box = _node_box(child, size, ctx)
            if box is not None:
                prims = []
                for p in box.prims:
                    if p[0] == "text" and p[4] in ("mi", "mr"):
                        prims.append(("text", p[1], p[2], p[3], style, p[5]))
                    else:
                        prims.append(p)
                parts.append(Box(box.w, box.asc, box.desc, prims))
        return _hbox(parts) if parts else Box(0, size * 0.7, size * 0.2, [])
    if kind == "frac":
        return _frac_box(node, size, ctx)
    if kind == "sqrt":
        return _sqrt_box(node, size, ctx)
    if kind == "script":
        return _script_box(node, size, ctx)
    if kind == "bigop":
        return _bigop_box(node, size, ctx)
    if kind == "limitop":
        return _limitop_box(node, size, ctx)
    if kind == "lr":
        return _lr_box(node, size, ctx)
    if kind == "overline":
        return _overline_box(node, size, ctx)
    if kind == "matrix":
        return _matrix_box(node, size, ctx)
    if kind == "newline":
        return None
    return None


def _frac_box(node: dict, size: float, ctx) -> Box:
    ssize = size * 0.94
    num = _nodes_box(node.get("num") or [], ssize, ctx)
    den = _nodes_box(node.get("den") or [], ssize, ctx)
    gap = 0.14 * size
    bar_w = max(num.w, den.w) + 0.22 * size
    thickness = max(1.0, size * 0.055)
    w = bar_w
    asc = num.h() + gap + thickness / 2 + 0.02 * size
    desc = den.h() + gap + thickness / 2
    prims: list[tuple] = []
    # 分子
    dx = (w - num.w) / 2
    top_y = -(asc - thickness / 2 - gap)  # 分子基线
    prims.extend(_shift_prim(p, dx, top_y) for p in num.prims)
    # 分母
    dx = (w - den.w) / 2
    bot_y = desc - thickness / 2 - gap
    prims.extend(_shift_prim(p, dx, bot_y) for p in den.prims)
    # 分数线
    prims.append(("rect", 0.0, -thickness / 2, w, thickness))
    return Box(w, asc, desc, prims)


def _sqrt_box(node: dict, size: float, ctx) -> Box:
    body = _nodes_box(node.get("body") or [], size, ctx)
    body_h = max(body.h(), size * 0.6)
    tick = 0.42 * size
    pad = 0.08 * size
    w = tick + body.w + pad
    asc = body.asc + 0.10 * size
    desc = body.desc + 0.04 * size
    top = -asc + 0.02 * size
    bottom = desc
    sw = max(1.0, size * 0.065)
    x0 = 0.02 * size
    pts = [
        (x0, -0.32 * body_h),
        (x0 + 0.16 * size, bottom),
        (x0 + tick, top),
        (x0 + tick + body.w + pad, top),
    ]
    prims = [("poly", pts, sw)]
    prims.extend(_shift_prim(p, tick, 0) for p in body.prims)
    box = Box(w, asc, desc, prims)
    idx = node.get("idx")
    if idx:
        ibox = _nodes_box(idx, size * 0.62, ctx)
        # 放到根号左上角
        iy = top - ibox.desc
        ix = 0.10 * size
        prims2 = list(box.prims)
        prims2.extend(_shift_prim(p, ix, iy) for p in ibox.prims)
        asc2 = max(asc, -iy + ibox.asc)
        box = Box(max(w, ix + ibox.w), asc2, desc, prims2)
    return box


def _script_box(node: dict, size: float, ctx) -> Box:
    base = node.get("base")
    base_box = _node_box(base, size, ctx) if base else Box(0, size * 0.7, size * 0.15, [])
    ssize = size * 0.68
    sup = _nodes_box(node.get("sup") or [], ssize, ctx) if node.get("sup") else None
    sub = _nodes_box(node.get("sub") or [], ssize, ctx) if node.get("sub") else None
    w = base_box.w
    if sup or sub:
        w += 0.05 * size + max(sup.w if sup else 0, sub.w if sub else 0)
    asc = base_box.asc
    desc = base_box.desc
    prims = list(base_box.prims)
    x = base_box.w + 0.05 * size
    if sup:
        sy = -0.34 * size
        prims.extend(_shift_prim(p, x, sy) for p in sup.prims)
        asc = max(asc, -sy + sup.asc)
    if sub:
        sy = 0.20 * size
        prims.extend(_shift_prim(p, x, sy) for p in sub.prims)
        desc = max(desc, sy + sub.desc)
    return Box(w, asc, desc, prims)


def _bigop_box(node: dict, size: float, ctx) -> Box:
    glyph_size = size * 1.55
    box = _text_box(node.get("t", ""), "mr", glyph_size, ctx)
    box = Box(box.w + 0.10 * size, box.asc, box.desc,
              [_shift_prim(p, 0.05 * size, 0) for p in box.prims])
    sup = node.get("sup")
    sub = node.get("sub")
    if not sup and not sub:
        return box
    # 大运算符的上下限由外层 script 处理，这里只叠加
    return box


def _limitop_box(node: dict, size: float, ctx) -> Box:
    return _text_box(node.get("t", ""), "mr", size, ctx)


def _lr_box(node: dict, size: float, ctx) -> Box:
    body = _nodes_box(node.get("body") or [], size, ctx)
    open_d = node.get("open") or ""
    close_d = node.get("close") or ""
    parts: list[Box] = []
    if open_d:
        parts.append(_delim_box(open_d, open_d.endswith("{") or open_d == "{", "open",
                                body.h(), size, ctx))
    parts.append(body)
    if close_d:
        parts.append(_delim_box(close_d, close_d == "}", "close", body.h(), size, ctx))
    return _hbox(parts)


def _delim_box(d: str, brace: bool, side: str, target_h: float, size: float, ctx) -> Box:
    need = max(target_h * 1.02, size)
    if need <= size * 1.28:
        return _text_box(d, "mr", size, ctx)
    h = need
    asc = h * 0.54
    desc = h * 0.46
    sw = max(1.0, size * 0.06)
    if d in ("(", ")"):
        rx = 0.20 * h
        ry = h / 2
        pts = []
        steps = 12
        for i in range(steps + 1):
            th = -3.14159 / 2 + 3.14159 * i / steps
            x = rx * (1 - _cos(th)) if d == "(" else rx * _cos(th)
            pts.append((x, -ry * _sin(th) * -1))
        # 修正 y 方向：sin 从 -1 到 1，-ry*sin 从 ry 到 -ry
        pts = []
        for i in range(steps + 1):
            th = -3.14159 / 2 + 3.14159 * i / steps
            y = -ry * _sin(th)
            x = rx * (1 - _cos(th)) if d == "(" else rx * _cos(th)
            pts.append((x, y))
        return Box(rx, asc, desc, [("poly", pts, sw)])
    if d in ("[", "]"):
        w = 0.22 * h
        y0, y1 = -asc + 0.02 * h, desc - 0.02 * h
        if d == "[":
            pts = [(w, y0), (0, y0), (0, y1), (w, y1)]
        else:
            pts = [(0, y0), (w, y0), (w, y1), (0, y1)]
        return Box(w, asc, desc, [("poly", pts, sw)])
    if d in ("{", "}"):
        # 用放大的字形近似花括号
        return _text_box(d, "mr", size * (h / (size * 1.05)), ctx)
    if d == "|" or d == "‖":
        return Box(sw, asc, desc, [("line", 0.0, -asc + 0.02 * h, 0.0,
                                    desc - 0.02 * h, sw)])
    return _text_box(d, "mr", size, ctx)


def _sin(x: float) -> float:
    import math
    return math.sin(x)


def _cos(x: float) -> float:
    import math
    return math.cos(x)


def _overline_box(node: dict, size: float, ctx) -> Box:
    body = _nodes_box(node.get("body") or [], size, ctx)
    sw = max(1.0, size * 0.05)
    y = -body.asc - 0.10 * size
    prims = list(body.prims)
    prims.append(("line", 0.0, y, body.w, y, sw))
    if node.get("arrow"):
        ah = 0.10 * size
        prims.append(("line", body.w - 0.18 * size, y - ah * 0.7,
                      body.w, y, sw))
        prims.append(("line", body.w - 0.18 * size, y + ah * 0.7,
                      body.w, y, sw))
    return Box(body.w, body.asc + 0.18 * size, body.desc, prims)


def _matrix_box(node: dict, size: float, ctx) -> Box:
    rows = node.get("rows") or []
    if not rows:
        return Box(0, size * 0.6, size * 0.2, [])
    cell_size = size * 0.94
    cells = [[_nodes_box(cell, cell_size, ctx) for cell in row] for row in rows]
    ncols = max(len(r) for r in cells)
    col_w = [0.0] * ncols
    row_h = []
    for row in cells:
        rh = 0.0
        for j, c in enumerate(row):
            col_w[j] = max(col_w[j], c.w)
            rh = max(rh, c.h())
        row_h.append(rh)
    gapx = 1.0 * size
    gapy = 0.45 * size
    w = sum(col_w) + gapx * (ncols - 1)
    h = sum(row_h) + gapy * (len(rows) - 1)
    asc = h * 0.56
    desc = h - asc
    prims = []
    y = -asc
    for i, row in enumerate(cells):
        rh = row_h[i]
        x = 0.0
        for j, c in enumerate(row):
            baseline = y + (rh + c.asc - c.desc) / 2
            dx = x + (col_w[j] - c.w) / 2
            prims.extend(_shift_prim(p, dx, baseline) for p in c.prims)
            x += col_w[j] + gapx
        y += rh + gapy
    env = node.get("env") or ""
    box = Box(w, asc, desc, prims)
    if "matrix" in env and env.startswith("p"):
        parts = [_delim_box("(", False, "open", h, size, ctx), box,
                 _delim_box(")", False, "close", h, size, ctx)]
        return _hbox(parts)
    if "matrix" in env and env.startswith("b"):
        parts = [_delim_box("[", False, "open", h, size, ctx), box,
                 _delim_box("]", False, "close", h, size, ctx)]
        return _hbox(parts)
    return box


class MathError(Exception):
    pass


def layout(src: str, size: float, measure) -> tuple[Box, str]:
    """排版公式。返回 (Box, 错误信息)；解析失败时返回 Unicode 文本盒子。"""
    src = (src or "").strip()
    if not src:
        return Box(0, size * 0.6, size * 0.2, []), ""
    try:
        parser = _Parser(src)
        nodes = parser.parse_until(set())
        box = _nodes_box(nodes, float(size), _Ctx(measure))
        if box.w <= 0 and box.prims:
            return box, ""
        if box.w <= 0:
            raise MathError("empty")
        return box, ""
    except Exception as exc:  # 兜底：转成普通文本
        text = to_unicode(src)
        w, asc, desc = measure(text, "mr", float(size))
        return Box(w, asc, desc, [("text", 0.0, 0.0, text, "mr", float(size))]), str(exc)


class _Ctx:
    def __init__(self, measure):
        self.measure = measure
