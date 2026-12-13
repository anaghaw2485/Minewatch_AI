import time
import numpy as np
import onnxruntime as ort

MODEL_PATH = "../checkpoints/minewatch_siamese.onnx"

before = np.random.rand(1, 3, 256, 256).astype(np.float32)
after = np.random.rand(1, 3, 256, 256).astype(np.float32)

for threads in [1, 2, 4, 6, 8]:

    options = ort.SessionOptions()
    options.intra_op_num_threads = threads
    options.inter_op_num_threads = 1

    session = ort.InferenceSession(
        MODEL_PATH,
        sess_options=options,
        providers=["CPUExecutionProvider"]
    )

    # Warm-up
    for _ in range(5):
        session.run(None, {"before": before, "after": after})

    start = time.perf_counter()

    for _ in range(30):
        session.run(None, {"before": before, "after": after})

    elapsed = time.perf_counter() - start

    average = elapsed / 30

    print(
        f"Threads: {threads} | "
        f"Average: {average:.4f}s | "
        f"Estimated 798 patches: {average * 798:.2f}s"
    )