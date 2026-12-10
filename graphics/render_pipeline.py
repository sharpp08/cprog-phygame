"""Ordered render passes with opt-in per-pass profiling."""
from __future__ import annotations
from collections import deque
from time import perf_counter
from typing import Callable

class RenderPipeline:
    """Execute named render callbacks in registration order."""
    def __init__(self,sample_window:int=120)->None:
        self._passes:list[tuple[str,Callable[[dict],None]]]=[]
        self._samples:dict[str,deque]={}
        self.last_timings:dict[str,float]={}
        self.sample_window=max(1,int(sample_window))
        self.profiling_enabled=False
    def register(self,name:str,callback:Callable[[dict],None])->None:
        if not name or not callable(callback):
            raise ValueError("A render pass needs a name and callable")
        if any(existing==name for existing,_ in self._passes):
            raise ValueError(f"Render pass already registered: {name}")
        self._passes.append((name,callback))
        self._samples[name]=deque(maxlen=self.sample_window)
    def unregister(self,name:str)->bool:
        before=len(self._passes)
        self._passes=[(n,cb) for n,cb in self._passes if n!=name]
        self._samples.pop(name,None)
        self.last_timings.pop(name,None)
        return len(self._passes)!=before
    def run(self,context:dict|None=None)->None:
        ctx=context if context is not None else {}
        if not self.profiling_enabled:
            for _,callback in self._passes:
                callback(ctx)
            return
        timings={}
        for name,callback in self._passes:
            started=perf_counter()
            callback(ctx)
            elapsed=(perf_counter()-started)*1000.0
            timings[name]=elapsed
            self._samples[name].append(elapsed)
        self.last_timings=timings
    def timing_summary(self)->list[tuple[str,float]]:
        summary=[(name,sum(samples)/len(samples))
                 for name,samples in self._samples.items() if samples]
        return sorted(summary,key=lambda item:item[1],reverse=True)
    def pass_names(self)->tuple[str,...]:
        return tuple(name for name,_ in self._passes)
