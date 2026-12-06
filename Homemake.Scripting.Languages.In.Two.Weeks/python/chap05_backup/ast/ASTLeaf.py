from collections.abc import Iterator

from . ASTree import ASTree




class ASTLeaf(ASTree):
    """叶子节点，持有一个 Token。

    等价于 Java:
        public class ASTLeaf extends ASTree
    """

    # 等价于 Java 的 static ArrayList<ASTree> empty
    # 类级别共享的空列表，children() 始终返回它的迭代器
    empty: tuple = ()

    def __init__(self, t: Token):
        self.token_ = t

    # --- ASTree 抽象方法实现 ---
    def child(self, i: int) -> ASTree:
        # 等价于 Java: throw new IndexOutOfBoundsException()
        raise IndexError("ASTLeaf has no children")

    def numChildren(self) -> int:
        return 0

    def children(self) -> Iterator[ASTree]:
        # 等价于 Java: return empty.iterator();
        return iter(ASTLeaf.empty)

    def location(self) -> str:
        # 等价于 Java: return "at line " + token.getLineNumber();
        return "at line " + str(self.token_.getLineNumber())

    # --- 额外访问器 ---
    def token(self) -> Token:
        return self.token_

    # --- 打印 ---
    def to_string(self) -> str:
        # 等价于 Java 的 toString()
        return self.token_.getText()

    def __str__(self) -> str:
        return self.token_.getText()