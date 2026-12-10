"""Bounded least-recently-used cache for reusable runtime resources."""
from __future__ import annotations
from collections import OrderedDict
from typing import Generic, TypeVar
K=TypeVar("K")
V=TypeVar("V")

class LRUCache(OrderedDict, Generic[K,V]):
    """Dictionary-compatible LRU cache with a strict entry limit."""
    def __init__(self,max_entries:int=256)->None:
        super().__init__()
        self.max_entries=max(1,int(max_entries))
        self.hits=0
        self.misses=0
        self.evictions=0
    def __getitem__(self,key:K)->V:
        value=super().__getitem__(key)
        self.move_to_end(key)
        self.hits+=1
        return value
    def get(self,key:K,default=None):
        try:
            return self[key]
        except KeyError:
            self.misses+=1
            return default
    def __setitem__(self,key:K,value:V)->None:
        if key in self:
            self.move_to_end(key)
        super().__setitem__(key,value)
        while len(self)>self.max_entries:
            self.popitem(last=False)
            self.evictions+=1
    def stats(self)->dict:
        return {"entries":len(self),"capacity":self.max_entries,
                "hits":self.hits,"misses":self.misses,
                "evictions":self.evictions}
