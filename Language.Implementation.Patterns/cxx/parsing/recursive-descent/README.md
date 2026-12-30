我读了 `parsing/recursive-descent` 下全部文件，并在 `/tmp` 里**实际编译 + 运行**了多个测试用例（避免污染你的仓库）。下面是完整分析。

---

## 一、目录构成

```
Lexer.hpp/.cpp          复用自 ../lexer，完全一致（字符流基类）
ListLexer.hpp/.cpp      复用自 ../lexer，仅微调（新增 LETTER() 规则）
Token.hpp/.cpp          复用自 ../lexer，Token.hpp 新增默认构造
Parser.hpp/.cpp         ★ 新增：解析器基类（单个 lookahead + match/consume）
ListParser.hpp/.cpp     ★ 新增：List 文法的递归下降解析器
NameList.g              ★ 新增：ANTLR 文法规格（仅作文档，不参与编译）
Test.cpp / test.sh      改为驱动 Parser
CMakeLists.txt / Makefile / build_by_cmake.sh  与 ../lexer 完全相同
```

与 `../lexer` 的 `diff -rq` 实测结果：只有 `ListLexer.hpp`、`Token.hpp`、`Test.cpp`、`test.sh` 不同，加上新增的 `Parser.*`/`ListParser.*`/`NameList.g`；其余文件字节级一致（说明这是**从 lexer 目录复制演进**而来）。

---

## 二、与上一目录的三处代码差异

### 1. `ListLexer.hpp`：把字符类提升为一条"文法规则"

```cpp
// NAME : LETTER+ ;
Token NAME_() {
    std::string buf;
    do { buf.push_back(c); LETTER(); } while (isLETTER());   // 原来是 consume()
    return Token{NAME, buf};
}
// LETTER : 'a'..'z'|'A'..'Z' ;
void LETTER() {
    if (isLETTER()) consume();
    else throw std::runtime_error("expecting LETTER; found " + ...);
}
```

- 原来 `NAME_()` 里直接写 `consume()`；现在改成调用具名规则 `LETTER()`，**与 `NameList.g` 的语法规则一一对应**，这是"手工递归下降"代码生成的典型风格（书上第 3 章的做法）。
- `LETTER()` 里的 `throw` 其实是**防御性死代码**：进入循环前 `nextToken()` 已保证 `isLETTER()` 为真，`while (isLETTER())` 也保证下一次进循环体时仍是字母。

### 2. `Token.hpp`：新增默认构造

```cpp
Token(): type(0) {}
```

原因很直接：`Parser` 里有个**值成员** `Token lookahead;`（`Parser.hpp:12`），它在 `Parser` 构造体执行 `consume()` 之前就必须能被默认构造出来。`type(0)` 对应 `tokenNames[0] == "n/a"`。

### 3. `Test.cpp`：从"打印 token"变成"驱动解析"

```cpp
auto lexer = std::make_unique<ListLexer>(argv[1]);
ListParser parser(std::move(lexer));   // 所有权转移给 Parser
parser.list();                          // 从开始符号 list 开始解析
```

词法层的循环打印被删掉，解析成功就没有任何输出（静默成功）。

---

## 三、核心新增：`Parser` 基类（`Parser.hpp` / `Parser.cpp`）

```cpp
class Parser {
protected:
    std::unique_ptr<Lexer> input;   // 所有权持有（多态）
    Token lookahead;                // 当前 1 个前瞻 token
public:
    Parser(std::unique_ptr<Lexer> input_) : input(std::move(input_)) { consume(); }
    virtual ~Parser() = 0;

    void match(int x) {
        if (lookahead.type == x) consume();
        else throw std::runtime_error("expecting " + input->getTokenName(x)
                                      + "; found " + lookahead.toString());
    }
    void consume() { lookahead = input->nextToken(); }
};
```

几个设计要点：

| 要点 | 说明 |
|---|---|
| **单 token 前瞻（LL(1)）** | 整个 parser 只缓存 1 个 token `lookahead`。这是"预测式解析 / predictive parsing"的最小形态 |
| **构造函数预读** | 构造时就 `consume()` 一次，把第一个 token 装进 `lookahead`，之后所有判断都基于它 |
| **`consume()` 语义** | 名字容易误会——它是"从 lexer 拉下一个 token 覆盖 lookahead"，等价于其它实现里的 `LT(1)`+前移 |
| **`match(x)` 契约** | "断言 lookahead 类型为 x 并前进；否则报错"，对应文法的终结符匹配 |
| **多态所有权** | `std::unique_ptr<Lexer>` + `virtual ~Lexer()`，Parser 只面向抽象 `Lexer`，换成 `BacktrackLexer` 无需改 Parser |
| **`virtual ~Parser() = 0` + `Parser.cpp` 里定义 `Parser::~Parser(){}`** | 纯虚析构让 Parser 成为抽象类（不能被直接实例化），同时该析构允许通过基类指针正确析构 |
| **错误信息友好** | 用 `input->getTokenName(x)` 和 `lookahead.toString()` 拼出 `expecting RBRACK; found <'<EOF>',<EOF>>` |

> ⚠️ 遗留耦合：`lookahead.toString()` 仍硬编码 `ListLexer::tokenNames`（`Token.cpp:9`），所以尽管 `Parser` 是通用基类，错误消息在换成别的 Lexer 时会取错名字表。`getTokenName` 已经虚化了却没被 Token 用到，是这份代码可以修的地方。

---

## 四、`ListParser`：文法 → 递归下降函数 的对应

`NameList.g` 给出规格：

```
list     : '[' elements ']' ;
elements : element (',' element)* ;
element  : NAME | list ;
NAME     : LETTER+ ;
LETTER   : 'a'..'z'|'A'..'Z';
WS       : (' '|'\t'|'\n'|'\r')+ {skip();} ;
```

手写代码（`ListParser.hpp`）与规则逐条对应：

| 文法规则 | 代码 | 实现套路 |
|---|---|---|
| `list : '[' elements ']'` | `match(LBRACK); elements(); match(RBRACK);` | 串接（EBNF sequence）→ 顺序调用 |
| `elements : element (',' element)*` | `element(); while (lookahead.type == COMMA) { match(COMMA); element(); }` | EBNF `*` → `while` 循环 + 前瞻判定 |
| `element : NAME \| list` | `if (lookahead.type == NAME) match(NAME); else if (lookahead.type == LBRACK) list(); else throw ...` | EBNF 选择 → `if/else if` + 前瞻选择 |
| 嵌套 `list` | `element()` 里直接递归调用 `list()` | 右递归（括号嵌套天然下降，不会无限递归） |
| `NAME : LETTER+` | `NAME_() { do{...LETTER();}while(isLETTER()); }` | EBNF `+` → `do-while`（最长匹配） |
| `WS` | `WS() { while(空白) consume(); }` + `nextToken` 里 `continue` | 跳过不产生 token |

**为什么只需要 1 个 lookahead 就够？** 因为该文法对每条产生式的前缀集合（FIRST 集）互不相交：

- `list` 只看 `[`
- `elements`/`element` 看 `NAME` 或 `[`
- 循环的退出条件看 `COMMA`

这是标准的 **LL(1) 文法**。这就是为什么 `recursive-descent` 目录**不需要** `backtrack` 目录里的 `mark()/release()` 试探机制，也不需要 `memoize` 的 `_parseRule()` 缓存。

**`element()` 的错误分支**：
```cpp
else throw std::runtime_error("expecting name or list; found " + lookahead.toString());
```
这是所有语法错误最终的落点（当 lookahead 既不是 NAME 也不是 LBRACK 时）。

**执行轨迹（`[a, [b, c], d]`）**：

```
Parser ctor        lookahead = <'[',LBRACK>
list()   match(LBRACK)   lookahead = <'a',NAME>
elements(): element() match(NAME) lookahead = <',',COMMA>
  while COMMA: match(COMMA)  lookahead = <'[',LBRACK>
               element() -> list()  match(LBRACK)    lookahead = <'b',NAME>
                                    elements() ...    (递归同上)
                                    match(RBRACK)     lookahead = <',',COMMA>
  while COMMA: match(COMMA)  lookahead = <'d',NAME>
               element() match(NAME) lookahead = <']',RBRACK>
  while 退出
match(RBRACK)              lookahead = <<EOF>,<EOF>>
解析成功（返回 main，exit 0）
```

---

## 五、编译与实测结果

`/tmp` 里 `make` 构建成功（`g++ -Wall -std=c++14`，无警告）。用 9 组输入实测：

| 输入 | 结果 | 说明 |
|---|---|---|
| `[a, b]` | exit 0，静默成功 | 基本场景 |
| `[a, [b, c], d]` | exit 0 | 嵌套 list，验证递归 |
| `[a, [b]]` | exit 0 | 单元素嵌套 |
| `[a, ]` | abort, `expecting name or list; found <']',RBRACK>` | `elements → element()` 处报错，因为 `,` 后面必须有元素 |
| `[a,]` | 同上 | 同一条规则，空白无关 |
| `[a, b` | abort, `expecting RBRACK; found <<EOF>,<EOF>>` | `list()` 的收尾 `match(RBRACK)` 报错，能正确报出 EOF token |
| `a, b` | abort, `expecting LBRACK; found <'a',NAME>` | 开始符号 `list()` 第一条 `match` 报错 |
| `[a b]` | abort, `expecting RBRACK; found <'b',NAME>` | 缺逗号被 `match(RBRACK)` 捕获 |
| `[a, b] garbage` | **exit 0（误通过）** | ⚠️ 见下节问题 1 |
| `[a, b]]` | **exit 0（误通过）** | ⚠️ 同上 |
| `[[[]]]` | abort, `expecting name or list; found <']',RBRACK>` | 文法里 `elements` 要求 ≥1 个元素，空 list 非法，行为正确 |
| 空串 `""` | abort, `basic_string::at: __n (which is 0) >= this->size() (which is 0)` | 见下节问题 3 |
| 无参数 | abort, `basic_string: construction from null`（`argv[1]` 越界读到 nullptr） | 见下节问题 2 |

---

## 六、这份实现的问题与可改进点

1. **没有校验输入是否消费完（最实质的问题）**
   `ListParser::list()` 只匹配了 `[ elements ]`，没在结束后 `match(EOF_TYPE)`。所以 `[a, b] garbage`、`[a, b]]` 都被判为成功。对比 `parsing/backtrack` 目录的 `BacktrackParser` 就写了 `list(); match(Lexer::EOF_TYPE);`——那边已修正。`Parser` 基类里若有 `match` 就能直接加：
   ```cpp
   void list() { match(LBRACK); elements(); match(RBRACK); }
   // 调用方: parser.list(); parser.match(Lexer::EOF_TYPE);  (但 match 是 public，可行)
   ```
   实际在这里 `Parser::match` 是 `public`，`Test.cpp` 可以直接 `parser.match(Lexer::EOF_TYPE);`，一行就能补上。

2. **`Test.cpp` 不检查 `argc`**
   `argv[1]` 直接传，缺少参数时是越界读空指针（UB），实测直接 `std::logic_error` 崩溃。上一个目录 `../lexer/Test.cpp` 有 `if (argc < 2) { Usage... }` 的检查，这里反而**退化**了。

3. **异常无兜底**
   `main` 没有 `try/catch`，所有 `std::runtime_error` 都逃逸成 `terminate()` + core dump（exit 134）。`test.sh` 里的后两个用例正是故意触发错误，脚本里缺少说明会让使用者误以为程序就是"崩"的。

4. **`Lexer` 构造空输入仍会 `out_of_range`**（从上一目录原样继承的缺陷）：
   ```cpp
   c = input.at(p);  // 空串时 p=0 越界
   ```
   应为 `c = input.empty() ? EOF : input.at(p);`。

5. **`Token::toString()` 与 `ListLexer` 硬耦合**（原样继承）
   `Parser::match` 的错误信息调用 `lookahead.toString()`，换 Lexer 就会取错名字表。建议把名字表查询交给 `Lexer::getTokenName`。

6. **`Parser.cpp` / `ListParser.cpp` 是近乎空的编译单元**
   - `Parser.cpp` 只有 `Parser::~Parser() {}`（纯虚析构的体外定义，**必须有**）。
   - `ListParser.cpp` 只有一行 `#include "ListParser.hpp"`，完全可省；保留它只是沿用本仓库"一个 `.hpp` 配一个 `.cpp`"的惯例（Makefile/CMake 都是 `ls *.cpp` 自动收集）。

7. **`LETTER()` 的抛错分支不可达**（见上文），属于"按规则写代码"的仪式性代码，无害但会让覆盖率看起来有空白。

---

## 七、和 `NameList.g` 的关系

`NameList.g` 是 ANTLR 文法（书里的源规格），**不参与构建**（Make 只编 `*.cpp`）。它的作用是：

- 作为"这个目录实现的是哪条文法"的**规格文档**；
- 之后 `parsing/antlr` 目录才会真正用 ANTLR 从 `.g`/`.g4` 生成 `*Lexer.cpp`/`*Parser.cpp`。
- 小差异：`.g` 里 `WS : (...)+ {skip();}` 用 `+`，手写 `WS()` 用 `*` 循环——因为 `nextToken()` 只在看到空白时才调用 `WS()`，两者效果等价（`+` 至少吃一个，`*` 吃零个或多个）。

---

## 八、在系列中的位置

```
lexer/            只看 token 流，没有语法结构校验
recursive-descent/  ★ 本目录：LL(1) 预测式解析，每规则一个函数，1 个 lookahead，出错立即抛异常终止
backtrack/         同一 Lexer/Parser 骨架上加 LT(i)/LA(i) 多 token 前瞻 + mark/release 试探回溯
memoize/           在 backtrack 基础上给 _parseRule 加 memo 缓存，避免指数级回溯
multi/             多规则起始符号（stat + assign 等）
antlr/             用 ANTLR 工具从 .g4 自动生成
```

本目录相比 `lexer/` 的增量恰好是：**`Parser`(lookahead + match/consume) + `ListParser`(文法规则函数) + 收尾接上 `Test.cpp`**，是整套系列里从"词法"跨进"语法"的第一步。它的局限（只支持 LL(1)、输入不判 EOF、异常直接崩）也正好是后面各目录要逐一解决的问题。

---

### 附：一个环境观察

我操作期间发现 `parsing/lexer/` 下多出了一个 `README.md`（17:10 生成，内容是上一轮我给你的那份分析被保存下来了），并且 lexer 目录里的 `*.o` / `Test` 可执行文件已被清理（只剩源码）。这不影响本次分析——本次编译验证全部在 `/tmp/rdtest` 里进行，没有改动仓库任何文件。