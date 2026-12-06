from collections.abc import Iterator

from ast.ASTree import ASTree

class ASTList(ASTree):
    """持有子节点列表的 AST 节点。

    等价于 Java:
        public class ASTList extends ASTree
    """

    def __init__(self, lst: list[ASTree]):
        # Java 直接持有传入的 List 引用；Python 同样保留该列表引用
        self.children_list: list[ASTree] = lst

    def child(self, i: int) -> ASTree:
        return self.children_list[i]

    def numChildren(self) -> int:
        return len(self.children_list)

    def children(self) -> Iterator[ASTree]:
        return iter(self.children_list)

    def to_string(self) -> str:
        # 等价于 Java 的 toString()
        parts = []
        for t in self.children_list:
            parts.append(str(t))
        return "(" + " ".join(parts) + ")"

    def __str__(self) -> str:
        return self.to_string()

    def location(self) -> str | None:
        # 返回第一个非 None 的子节点位置；都没有则返回 None
        for t in self.children_list:
            s = t.location()
            if s is not None:
                return s
        return None