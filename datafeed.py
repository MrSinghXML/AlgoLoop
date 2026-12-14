import io, os, pickle, zipfile, zstandard
from pathlib import Path

TICK_ROOT=Path(os.environ.get('ALGOLOOP_TICKS','D:/TICK_DATA')).resolve()

class Reader(pickle.Unpickler):
    allowed = set("""datetime.datetime datetime.date pandas.core.frame.DataFrame
    pandas.core.internals.managers.BlockManager pandas._libs.internals._unpickle_block
    numpy.core.multiarray._reconstruct numpy.ndarray numpy.dtype builtins.slice
    pandas.core.indexes.base._new_Index pandas.core.indexes.base.Index
    pandas.core.indexes.range.RangeIndex""".split())

    def find_class(self, module, name):
        if module + '.' + name not in self.allowed:
            raise ValueError((module, name))
        return super().find_class(module, name)

def load(day, root=TICK_ROOT,master_only=False):
    with zipfile.ZipFile(Path(root)/f'{day}_tick_data.zip') as z:
        def read(prefix):
            name, = [n for n in z.namelist() if n.startswith(prefix)]
            with zstandard.ZstdDecompressor().stream_reader(z.open(name)) as raw:
                return Reader(io.BufferedReader(raw)).load()
        if master_only:return read('instrument')
        return read('instrument'), read('tick_data')
