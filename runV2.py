# runV2.py —— 主入口：调用 single-gene-nb 生成候选，(可选) 计算 insight 分数 + MFE，写 <gene>_final.csv
import argparse, os, sys, subprocess
from pathlib import Path
import numpy as np
import pandas as pd

BASE_DIR   = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "outputs"
OUTPUT_DIR.mkdir(exist_ok=True)

def parse_args():
    p = argparse.ArgumentParser(description="UTR pipeline (GAN + insight + MFE)")
    p.add_argument("-g", "--gene", required=True)
    p.add_argument("-l", "--length", type=int, default=80)
    p.add_argument("-n", "--num",    type=int, default=10)
    # 同时接受 --gc_min / -gc_min（为与 app.py 保持兼容）
    p.add_argument("--gc_min", "-gc_min", type=float, default=0.6)
    p.add_argument("--gc_max", "-gc_max", type=float, default=0.6)
    return p.parse_args()

def call_single_gene(gene: str, num: int, length: int, gc_min: float, gc_max: float):
    # single-gene-nb.py 的 -gc 接受负的“百分数”：0.60 -> -60
    gc = (gc_min + gc_max) / 2.0
    gc_arg = f"-{int(round(gc * 100))}"
    cmd = [
        sys.executable,
        str(BASE_DIR / "single-gene-nb.py"),
        "-g", gene,
        "-bs", str(num),
        "-gc", gc_arg,
        "-l",  str(length),
        "-s",  "1"
    ]
    print("[runV2] calling:", " ".join(cmd))
    subprocess.run(cmd, cwd=str(BASE_DIR), check=True)

    # 兼容两种命名
    cands = [
        OUTPUT_DIR / f"best_seqs_{gene}.txt",
        OUTPUT_DIR / f"{gene}_best_seqs.txt"
    ]
    path = next((p for p in cands if p.exists()), None)
    if path is None:
        raise FileNotFoundError("best sequences file not produced by single-gene-nb.py")
    seqs = [ln.strip() for ln in path.read_text().splitlines() if ln.strip()]
    if not seqs:
        raise RuntimeError("no sequences generated")
    return seqs

def maybe_insight_scores(seqs):
    """尽量用 insight 打分；没有依赖/权重就退化为 GC 打分（不中断流水线）"""
    try:
        from insight import ConvTransformerPredictor, alphabet, device, fitness_function
        model = ConvTransformerPredictor(alphabet)
        try:
            model.eval()
        except Exception:
            pass
        scores = []
        for s in seqs:
            try:
                scores.append(float(fitness_function(s, model, device)))
            except Exception:
                scores.append(np.nan)
        return scores, "insight"
    except Exception as e:
        print(f"[runV2][WARN] insight not available: {e}")
        # 兜底：按 GC 比例给分
        def gc_frac(x: str) -> float:
            x = x.upper()
            g = x.count("G") + x.count("C")
            return g/len(x) if len(x) else 0.0
        return [gc_frac(s) for s in seqs], "gc_fallback"

def maybe_mfe(seqs):
    """尽量用 ViennaRNA 的 RNA.fold；没有就返回 NaN（不中断）"""
    try:
        import RNA  # pip install ViennaRNA 很难在 Win/云上装，这里可选
    except Exception as e:
        print(f"[runV2][WARN] RNAfold not available: {e}")
        return [np.nan]*len(seqs), False
    out = []
    for s in seqs:
        try:
            structure, mfe = RNA.fold(s.replace("T","U"))
            out.append(float(mfe))
        except Exception:
            out.append(np.nan)
    return out, True

def main():
    args = parse_args()
    seqs = call_single_gene(args.gene, args.num, args.length, args.gc_min, args.gc_max)
    ins_scores, ins_mode = maybe_insight_scores(seqs)
    mfes, has_rna = maybe_mfe(seqs)

    df = pd.DataFrame({
        "sequence": seqs,
        "insight_score": ins_scores,
        "mfe_kcal_mol": mfes
    })
    csv_path = OUTPUT_DIR / f"{args.gene}_final.csv"
    df.to_csv(csv_path, index=False, encoding="utf-8")
    print(f"[runV2] wrote {csv_path} | insight={ins_mode} | RNAfold={'on' if has_rna else 'off'}")

if __name__ == "__main__":
    main()
