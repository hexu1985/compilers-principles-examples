import re
from io import IOBase

from stone.ParseException import ParseException
from stone.Token import Token


class NumToken(Token):
    def __init__(self, line, v):
        super().__init__(line)
        self.value = v

    def isNumber(self):
        return True

    def getText(self):
        return str(self.value)

    def getNumber(self):
        return self.value


class IdToken(Token):
    def __init__(self, line, id_):
        super().__init__(line)
        self.text = id_

    def isIdentifier(self):
        return True

    def getText(self):
        return self.text


class StrToken(Token):
    def __init__(self, line, str_):
        super().__init__(line)
        self.literal = str_

    def isString(self):
        return True

    def getText(self):
        return self.literal


class Lexer:
    # Java 原正则。注意：Java 的 \p{Punct} 是 ASCII 标点，
    # 等价于 Python 中 [!"#$%&'()*+,\-./:;<=>?@\[\\\]^_`{|}~]
    regexPat = (
        r"\s*((//.*)|([0-9]+)|(\"(\\\"|\\\\|\\n|[^\"])*\")"
        r"|[A-Z_a-z][A-Z_a-z0-9]*|==|<=|>=|&&|\|\||"
        r"[!\"#$%&'()*+,\-./:;<=>?@\[\\\]^_`{|}~])?"
    )

    def __init__(self, r):
        if isinstance(r, str):
            import io
            r = io.StringIO(r)
        self.pattern = re.compile(self.regexPat, re.UNICODE)
        self.queue = []
        self.hasMore = True
        # 用逐行读取模拟 LineNumberReader
        self.reader = r
        self._line_number = 0

    def read(self):
        if self._fill_queue(0):
            return self.queue.pop(0)
        else:
            return Token.EOF

    def peek(self, i):
        if self._fill_queue(i):
            return self.queue[i]
        else:
            return Token.EOF

    def _fill_queue(self, i):
        while i >= len(self.queue):
            if self.hasMore:
                self._read_line()
            else:
                return False
        return True

    def _read_line(self):
        try:
            line = self.reader.readline()
        except (IOError, OSError) as e:
            raise ParseException(e)

        if line == "":
            self.hasMore = False
            return

        # 去掉行尾换行符（模拟 readLine）
        if line.endswith("\n"):
            line = line[:-1]
            if line.endswith("\r"):
                line = line[:-1]

        self._line_number += 1
        lineNo = self._line_number

        pos = 0
        endPos = len(line)
        while pos < endPos:
            m = self.pattern.match(line, pos)
            if m:
                self._add_token(lineNo, m)
                pos = m.end()
            else:
                raise ParseException("bad token at line " + str(lineNo))
        self.queue.append(IdToken(lineNo, Token.EOL))

    def _add_token(self, lineNo, m):
        # group(1) 为整个匹配的主体（不含前导空白）
        group1 = m.group(1)
        if group1 is not None:  # 不是纯空白
            if m.group(2) is None:  # 不是注释
                if m.group(3) is not None:
                    token = NumToken(lineNo, int(group1))
                elif m.group(4) is not None:
                    token = StrToken(lineNo, self._to_string_literal(group1))
                else:
                    token = IdToken(lineNo, group1)
                self.queue.append(token)

    def _to_string_literal(self, s):
        sb = []
        length = len(s) - 1
        i = 1
        while i < length:
            c = s[i]
            if c == '\\' and i + 1 < length:
                c2 = s[i + 1]
                if c2 == '"' or c2 == '\\':
                    i += 1
                    c = s[i]
                elif c2 == 'n':
                    i += 1
                    c = '\n'
            sb.append(c)
            i += 1
        return "".join(sb)
