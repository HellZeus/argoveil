"""Petit programme à part, lancé par relecteur.py avec le Python fourni avec le modèle : onnxruntime n'existe pas pour le Python d'Argoveil.
Une ligne JSON reçue [phrase de preuve, fait] -> une ligne JSON rendue : probabilité que la phrase prouve le fait. S'arrête quand l'entrée se ferme."""
import json
import sys
from pathlib import Path

D = Path(sys.argv[1])
sys.path.insert(0, str(D / "outils"))
import numpy as np  # noqa: E402
import onnxruntime as O  # noqa: E402
from tokenizers import Tokenizer  # noqa: E402

mots = Tokenizer.from_file(str(D / "tokenizer.json"))
mots.enable_truncation(320, strategy="longest_first")
mots.no_padding()
o = O.SessionOptions()
o.intra_op_num_threads = int(sys.argv[2])
modele = O.InferenceSession(str(D / "modele.onnx"), o, providers=["CPUExecutionProvider"])
for ligne in sys.stdin:
    e = mots.encode(*json.loads(ligne))
    n = modele.run(None, {"input_ids": np.array([e.ids], np.int64), "attention_mask": np.array([e.attention_mask], np.int64)})[0][0]
    p = np.exp(n - n.max())
    print(json.dumps(float(p[0] / p.sum())), flush=True)
