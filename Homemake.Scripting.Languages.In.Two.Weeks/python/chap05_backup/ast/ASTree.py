from abc import ABC, abstractmethod
from collections.abc import Iterator


class ASTree(ABC):
    """抽象语法树节点基类。

    等价于 Java:
        public abstract class ASTree implements Iterable<ASTree>
    """

    @abstractmethod
    def child(self, i: int) -> ASTree:
        """返回第 i 个子节点。"""
        pass

    @abstractmethod
    def numChildren(self) -> int:
        """返回子节点数量。"""
        pass

    @abstractmethod
    def children(self) -> Iterator[ASTree]:
        """返回子节点迭代器。"""
        pass

    @abstractmethod
    def location(self) -> str:
        """返回该节点所在源码位置。"""
        pass

    def __iter__(self) -> Iterator[ASTree]:
        # 等价于 Java 的 iterator() { return children(); }
        return self.children()

    def __str__(self) -> str:
        return self.to_string() if hasattr(self, "to_string") else super().__str__()