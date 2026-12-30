我已经阅读了该目录下的全部源文件，并做了实际运行验证。下面是对 `parsing/lexer` 目录代码逻辑的完整分析。

---

## 一、整体结构

这个目录实现的是《Language Implementation Patterns》(第 3 章) 中最基础的**词法分析器框架**：用「手工编码 + 递归下降风格」的方式，把字符串 `[a, b, c, d]` 切分成 Token 流。

```
Token.hpp/.cpp          词素(Token)：type + text
Lexer.hpp/.cpp          抽象基类：字符流 + lookahead 指针 p/c，consume / match
ListLexer.hpp/.cpp      具体实现：列表文法 NAME / COMMA / LBRACK / RBRACK
Test.cpp                驱动：从 argv[1] 读取输入，循环 nextToken 打印
```

类关系为：`ListLexer` 继承 `Lexer`，`Lexer` 持有 `Token`。

---

## 二、逐文件逻辑

### 1. `Token.hpp` / `Token.cpp` —— Token

- 平凡数据类：`int type` + `std::string text`。
- `toString()` 输出格式 `<『text』,类型名>`，例如 `<'[' ,LBRACK>`。
- **注意一个设计上的耦合点**：`Token::toString()` 直接引用 `ListLexer::tokenNames[type]`（`Token.cpp:9`）。也就是说 Token 虽然看起来通用，但实际上硬绑定了 `ListLexer` 的类型名表——这是这份代码的简化/缺陷，换成 `BacktrackLexer`（`parsing/backtrack` 目录）就无法复用。基类里已经提供了 `virtual std::string getTokenName(int)`，其实 `toString()` 应该由 Lexer 来格式化，而不是 Token 自己查静态表。

### 2. `Lexer.hpp` / `Lexer.cpp` —— 字符流基类

核心状态（`protected`）：

| 成员 | 含义 |
|---|---|
| `std::string input` | 输入串 |
| `size_t p` | 当前字符下标（lookahead 指针） |
| `int c` | 当前字符（即 `input[p]`） |

- 常量：`EOF = -1`（字符级文件结束）、`EOF_TYPE = 1`（Token 级结束类型）。
  - 用 `#ifndef EOF` 包住是防止和 C 的 `EOF` 宏（`-1`）冲突，并且把静态量定义放在 `Lexer.cpp`（`const int Lexer::EOF;`），避免头文件里 ODR 重复定义。
- 构造时 `c = input.at(p)` 做「预读/prime lookahead」。
- `consume()`：`p++`，若 `p >= input.length()` 则 `c = EOF`，否则取下一个字符。
- `match(char x)`：若 `c == x` 就 consume，否则抛 `std::runtime_error`。
- 两个纯虚函数 `nextToken()` 和 `getTokenName(int)` 定义了子类契约。

**几个实现的瑕疵（实话实说）：**

1. 构造函数用 `input.at(p)`，**输入为空串时 `p=0` 会直接抛 `std::out_of_range`**，即 `./Test ""` 会崩。
2. `match()` 的报错分支里有两个 bug：
   ```cpp
   throw std::runtime_error(std::string("expecting")+x+"; found "+static_cast<char>(c));
   ```
   - `std::string + char` 是合法且预期的（`string::operator+(char)`），但 `static_cast<char>(c)` 在 `c == EOF(-1)` 时转成 `\377`，显示为不可打印字符。
   - 另外 `"expecting"+x` 之类写法在只加一个 char 时 OK，但整体含义要注意：`std::string("expecting") + x`。
   - 该 `match` 在 lexer 里实际没用到（`ListLexer` 没用它），是给后续 parser 复用留的接口。

### 3. `ListLexer.hpp` / `ListLexer.cpp` —— 具体词法分析器

Token 类型与编号：

```
n/a=0, <EOF>=1, NAME=2, COMMA=3, LBRACK=4, RBRACK=5
```

（`tokenNames[]` 下标必须与常量对齐，所以下标 1 留给 `<EOF>`，0 处填 `"n/a"`。）

文法（对应书里的 List 文法）：

```
list  : '[' elements ']' ;
elements : element (',' element)* ;
element : NAME ;
NAME : ('a'..'z'|'A'..'Z')+ ;
WS : (' '|'\t'|'\n'|'\r')* ;
```

代码实现（`nextToken()`）：

```cpp
while (c != EOF) {
    switch (c) {
        case ' ': case '\t': case '\n': case '\r': WS(); continue;   // 跳过空白后重进循环
        case ',': consume(); return Token{COMMA, ","};
        case '[': consume(); return Token{LBRACK, "["};
        case ']': consume(); return Token{RBRACK, "]"};
        default:
            if (isLETTER()) return NAME_();                            // 最长匹配
            throw std::runtime_error("invalid character: " + ...);    // 词法错误
    }
}
return Token{EOF_TYPE, "<EOF>"};
```

关键点：

- **空白跳过**：`WS()` 用 `while` 连续吞掉空白，然后 `continue` 回到 `while(c != EOF)` 继续看下一个有效字符——所以「输入全是空白」时循环会一路走到 `c == EOF`，自然返回 EOF token。
- **最长匹配（maximal munch）**：`NAME_()` 用 `do{...}while(isLETTER())`，保证 `abc` 被当作一个 NAME 而不是三个。do-while 很关键——首次进入时已知 `c` 是字母（do 先执行）。
- **单字符 token**：`,` `[` `]` 都是 `consume()` 后直接返回，`text` 就是该字符本身。
- **EOF 的两种形态**：`EOF = -1` 是字符级哨兵；`Token{EOF_TYPE, "<EOF>"}` 是 Token 级哨兵。`nextToken` 每次在流耗尽时反复返回 EOF token（多次调用是安全的幂等行为）。
- `getTokenName(int x)` 直接查 `tokenNames[x]`，**没有做越界检查**（`std::vector` 也没有，因为它是裸数组 `const char*[]`，越界是 UB）。

### 4. `Test.cpp` —— 驱动程序

```cpp
ListLexer lexer(argv[1]);
auto t = lexer.nextToken();
while (t.type != Lexer::EOF_TYPE) { std::cout << t.toString() << '\n'; t = lexer.nextToken(); }
std::cout << t.toString() << '\n';   // 打印 EOF
```

- 未给参数时打印 Usage 并 `return 1`。
- 循环直到 EOF_TYPE，最后再打印一次 EOF token（利用「已退出循环时 `t` 就是 EOF token」的约定，避免再调一次 `nextToken()`）。
- **没有 try/catch**：遇到非法字符时异常会一路逃出 `main`，导致 `terminate`。

### 5. 构建脚本

- `Makefile`：`g++ -Wall -std=c++14`，`$(shell ls *.cpp)` 自动收集所有 `.cpp`（所以新增文件不用改 Makefile），`%.o: %.cpp $(HEADERS)`（任何头文件变动全量重编），`clean` 目标清 `.o` 和 `Test`。
- `CMakeLists.txt`：C++14；`file(GLOB SOURCES *.cpp *.hpp)` 自动收集；`add_executable(Test ...)`；还用 `add_custom_command` + `add_custom_target(copy_scripts ALL)` 把 `test.sh` 复制到构建目录，用 `add_dependencies(Test copy_scripts)` 保证构建时脚本就位。
- `build_by_cmake.sh`：`cmake -S src -B build` + `cmake --build build -j 4`。
- `test.sh`：`./Test "[a, b, c, d]"`。

---

## 三、运行验证

`test.sh` 的输入 `[a, b, c, d]` 输出（实测）：

```
<'[',LBRACK>
<'a',NAME>
<',',COMMA>
<'b',NAME>
<',',COMMA>
<'c',NAME>
<',',COMMA>
<'d',NAME>
<']',RBRACK>
<'<EOF>',<EOF>>
```

非法字符 `./Test "[a, b, 1]"` 实测：

```
<'[',LBRACK>
<'a',NAME>
<',',COMMA>
<'b',NAME>
<',',COMMA>
terminate called after throwing an instance of 'std::runtime_error'
  what():  invalid character: 1
已中止 (核心已转储), exit=134
```

印证了上面说的「无异常处理会 abort」。

---

## 四、这套代码在系列中的位置

`parsing/` 下还有 `recursive-descent`、`backtrack`、`memoize`、`multi`、`antlr` 几个目录，它们都是同一文法（List 文法）在逐步加功能：

- 本目录 `lexer` = 只做词法，**没有 Parser**，是最底层的地基。
- `backtrack/` 里有一份几乎相同的 `Lexer.hpp/cpp`、`Token.hpp/cpp`，但 `BacktrackLexer` 扩展了 `=` 等 token，并新增 `Parser`（带 `LT`/`LA` 的 lookahead 缓冲）和 `BacktrackParser`（试探+回溯）。可以看到 `Token.cpp` 在那边就改成了引用 `BacktrackLexer::tokenNames`——说明这份 Token 的硬耦合确实在后续被复制粘贴地绕过了。

---

## 五、若要改进（可选，供参考，未改动任何文件）

1. `Lexer` 构造函数处理空输入：`c = input.empty() ? EOF : input.at(p);`。
2. 把 `Token::toString()` 的 token 类型名解析移到 `Lexer` 侧，消除 `Token → ListLexer` 的逆向依赖（例如 `toString(const Lexer&)` 或让 Token 只存 name 字符串）。
3. `Test.cpp` 包一层 `try/catch`，把 lexer 错误打印成友好信息而不是 abort。
4. `tokenNames` 越界保护（`getTokenName` 取值前检查范围，或改用 `std::array`/`std::vector` + `.at()`）。
5. `match()` 报错消息里的 `expecting` 与 `x` 之间缺个空格，且 EOF 显示为不可见字符，可改成 `EOF` 字样。

---

### 总结

`parsing/lexer` 是一个**手写词法分析器**的最小完整示例：`Lexer` 封装「输入串 + 当前位置 + 当前字符」并提供 `consume()`/`match()`；`ListLexer` 用 `switch(c)` + `isLETTER()` + 最长匹配 `NAME_()` 把输入切成 `LBRACK/NAME/COMMA/RBRACK` 并自动跳过空白；`Token` 用 `type + text` 表示词素；`Test.cpp` 循环取 token 直到 EOF。逻辑清晰、与书中的 List 文法一一对应，同时也存在空输入崩溃、Token 与 ListLexer 硬耦合、异常无兜底等可改进点。