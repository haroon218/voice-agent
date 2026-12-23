import os
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")  # small matrices: more threads only take the CPU from the speech models
