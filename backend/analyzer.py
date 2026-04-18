"""
Integrity Analysis Module
Computes similarity matrix, detects style shifts, calculates integrity score,
and generates explanations for suspicious sections.
"""

import math
import numpy as np
from typing import List, Dict, Tuple


FEATURE_KEYS = [
    "avg_sentence_length",
    "avg_word_length",
    "type_token_ratio",
    "stopword_frequency",
    "punctuation_frequency",
    "long_word_ratio",
    "comma_frequency",
]

FEATURE_LABELS = {
    "avg_sentence_length": "Sentence Length",
    "avg_word_length": "Word Length",
    "type_token_ratio": "Vocabulary Richness",
    "stopword_frequency": "Stopword Usage",
    "punctuation_frequency": "Punctuation Usage",
    "long_word_ratio": "Long Word Ratio",
    "comma_frequency": "Comma Usage",
}


def _features_to_vector(features: dict) -> np.ndarray:
    """Convert feature dict to numpy vector."""
    return np.array([features.get(k, 0) for k in FEATURE_KEYS], dtype=float)


def _cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    """Compute cosine similarity between two vectors."""
    dot = np.dot(a, b)
    norm_a = np.linalg.norm(a)
    norm_b = np.linalg.norm(b)
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return float(dot / (norm_a * norm_b))


def compute_similarity_matrix(chunks: List[dict]) -> List[List[float]]:
    """
    Compute pairwise cosine similarity matrix from chunk features.
    Returns NxN matrix as nested list.
    """
    n = len(chunks)
    vectors = [_features_to_vector(c["features"]) for c in chunks]

    # Normalize features (divide by mean so they center around 1.0, keeping them positive)
    matrix_data = np.array(vectors)
    if n > 1:
        means = matrix_data.mean(axis=0)
        means[means == 0] = 1e-9  # avoid division by zero
        matrix_data = matrix_data / means

    sim_matrix = np.ones((n, n))
    for i in range(n):
        for j in range(i + 1, n):
            # Calculate Euclidean distance between the mean-scaled features
            dist = float(np.linalg.norm(matrix_data[i] - matrix_data[j]))
            # Use smooth inverse distance mapped mapping rather than a hard cutoff
            sim = 1.0 / (1.0 + (dist ** 2))
            sim_matrix[i][j] = round(sim, 4)
            sim_matrix[j][i] = round(sim, 4)

    return sim_matrix.tolist()


def detect_suspicious_sections(
    chunks: List[dict],
    sim_matrix: List[List[float]],
    threshold: float = 0.55
) -> List[dict]:
    """
    Detect chunks with low similarity to neighbors.
    Returns list of suspicious section reports.
    """
    n = len(chunks)
    if n < 2:
        return []

    suspicious = []

    # Compute average features across all chunks for comparison
    all_features = {}
    for key in FEATURE_KEYS:
        values = [c["features"][key] for c in chunks]
        all_features[key] = {
            "mean": np.mean(values),
            "std": np.std(values) if len(values) > 1 else 0,
        }

    for i in range(n):
        # Average similarity of this chunk to all other chunks
        sims = [sim_matrix[i][j] for j in range(n) if i != j]
        avg_sim = float(np.mean(sims))

        # Check neighbor similarities
        neighbor_sims = []
        if i > 0:
            neighbor_sims.append(sim_matrix[i][i - 1])
        if i < n - 1:
            neighbor_sims.append(sim_matrix[i][i + 1])
        min_neighbor_sim = min(neighbor_sims) if neighbor_sims else avg_sim

        is_suspicious = bool(avg_sim < threshold or min_neighbor_sim < (threshold - 0.1))

        if is_suspicious:
            reasons = _generate_explanations(chunks[i], all_features)
            severity = "high" if avg_sim < 0.4 else "medium" if avg_sim < 0.55 else "low"
            suspicious.append({
                "chunk_id": i,
                "avg_similarity": round(avg_sim, 4),
                "min_neighbor_similarity": round(min_neighbor_sim, 4),
                "severity": severity,
                "reasons": reasons,
            })

        chunks[i]["is_suspicious"] = is_suspicious
        chunks[i]["avg_similarity"] = round(avg_sim, 4)
        chunks[i]["suspicion_reasons"] = _generate_explanations(chunks[i], all_features) if is_suspicious else []

    return suspicious


def _generate_explanations(chunk: dict, global_features: dict) -> List[str]:
    """Generate human-readable explanations for why a chunk is flagged."""
    reasons = []
    features = chunk["features"]

    for key in FEATURE_KEYS:
        value = features[key]
        mean = global_features[key]["mean"]
        std = global_features[key]["std"]

        if std == 0 or mean == 0:
            continue

        deviation = abs(value - mean) / mean * 100  # percentage deviation
        z_score = abs(value - mean) / std if std > 0 else 0

        if z_score > 1.5 and deviation > 20:
            direction = "higher" if value > mean else "lower"
            label = FEATURE_LABELS.get(key, key)
            reasons.append(
                f"{label} is {deviation:.0f}% {direction} than document average "
                f"({value:.2f} vs {mean:.2f})"
            )

    if not reasons:
        reasons.append("Overall writing style differs from the document's dominant pattern")

    return reasons


def calculate_integrity_score(sim_matrix: List[List[float]], n: int) -> dict:
    """
    Calculate the final integrity score.
    
    Formula:
    IntegrityScore = (0.5 × AvgSimilarity + 0.5 × ConsistencyScore) × 100
    
    Where:
    - AvgSimilarity = mean of upper-triangle similarities
    - ConsistencyScore = 1 / (1 + variance_of_similarities)
    """
    if n < 2:
        return {
            "integrity_score": 100.0,
            "avg_similarity": 1.0,
            "consistency_score": 1.0,
            "similarity_variance": 0.0,
        }

    # Extract upper triangle values (exclude diagonal)
    upper_triangle = []
    for i in range(n):
        for j in range(i + 1, n):
            upper_triangle.append(sim_matrix[i][j])

    avg_sim = float(np.mean(upper_triangle))
    variance = float(np.var(upper_triangle))
    consistency = 1.0 / (1.0 + variance * 10)  # Scale variance impact

    integrity = (0.5 * avg_sim + 0.5 * consistency) * 100
    integrity = max(0, min(100, integrity))

    return {
        "integrity_score": round(integrity, 1),
        "avg_similarity": round(avg_sim, 4),
        "consistency_score": round(consistency, 4),
        "similarity_variance": round(variance, 6),
    }


def estimate_ai_detection(chunks: List[dict]) -> dict:
    """
    Heuristic AI-generated text detection.
    
    AI text tends to have:
    - Very uniform sentence lengths (low variance)
    - Consistent vocabulary richness
    - Moderate stopword usage (not too high, not too low)
    - Uniform punctuation patterns
    
    Returns ai_score (0-100, higher = more likely AI) and reasons.
    """
    if len(chunks) < 2:
        return {"ai_score": 0, "confidence": "low", "indicators": []}

    features_data = {key: [] for key in FEATURE_KEYS}
    for chunk in chunks:
        for key in FEATURE_KEYS:
            features_data[key].append(chunk["features"][key])

    indicators = []
    ai_signals = 0
    total_checks = 0

    # Check 1: Sentence length uniformity (AI writes very consistent sentence lengths)
    sl_cv = np.std(features_data["avg_sentence_length"]) / (np.mean(features_data["avg_sentence_length"]) + 1e-9)
    total_checks += 1
    if sl_cv < 0.08:
        ai_signals += 1
        indicators.append("Unusually uniform sentence lengths across sections (CV={:.3f})".format(sl_cv))

    # Check 2: Vocabulary richness consistency
    ttr_cv = np.std(features_data["type_token_ratio"]) / (np.mean(features_data["type_token_ratio"]) + 1e-9)
    total_checks += 1
    if ttr_cv < 0.05:
        ai_signals += 1
        indicators.append("Very consistent vocabulary richness (CV={:.3f})".format(ttr_cv))

    # Check 3: Word length uniformity
    wl_cv = np.std(features_data["avg_word_length"]) / (np.mean(features_data["avg_word_length"]) + 1e-9)
    total_checks += 1
    if wl_cv < 0.03:
        ai_signals += 1
        indicators.append("Highly uniform word lengths suggest machine generation (CV={:.3f})".format(wl_cv))

    # Check 4: Stopword frequency consistency
    sw_cv = np.std(features_data["stopword_frequency"]) / (np.mean(features_data["stopword_frequency"]) + 1e-9)
    total_checks += 1
    if sw_cv < 0.04:
        ai_signals += 1
        indicators.append("Stopword usage is unnaturally consistent (CV={:.3f})".format(sw_cv))

    # Check 5: Punctuation consistency
    pf_cv = np.std(features_data["punctuation_frequency"]) / (np.mean(features_data["punctuation_frequency"]) + 1e-9)
    total_checks += 1
    if pf_cv < 0.05:
        ai_signals += 1
        indicators.append("Punctuation patterns show machine-like consistency (CV={:.3f})".format(pf_cv))

    ai_score = (ai_signals / total_checks) * 100

    if ai_score >= 60:
        confidence = "high"
    elif ai_score >= 30:
        confidence = "medium"
    else:
        confidence = "low"

    return {
        "ai_score": round(ai_score, 1),
        "confidence": confidence,
        "indicators": indicators,
    }


def build_feature_trends(chunks: List[dict]) -> dict:
    """Build feature trends across chunks for visualization."""
    trends = {key: [] for key in FEATURE_KEYS}
    for chunk in chunks:
        for key in FEATURE_KEYS:
            trends[key].append(chunk["features"][key])
    return trends


def full_analysis(chunks: List[dict]) -> dict:
    """Run the complete analysis pipeline on feature-extracted chunks."""
    n = len(chunks)

    if n == 0:
        return {
            "integrity_score": 0,
            "avg_similarity": 0,
            "consistency_score": 0,
            "num_chunks": 0,
            "num_suspicious": 0,
            "similarity_matrix": [],
            "suspicious_sections": [],
            "ai_detection": {"ai_score": 0, "confidence": "low", "indicators": []},
            "feature_trends": {},
            "chunks": [],
        }

    # Step 1: Compute similarity matrix
    sim_matrix = compute_similarity_matrix(chunks)

    # Step 2: Detect suspicious sections
    suspicious = detect_suspicious_sections(chunks, sim_matrix)

    # Step 3: Calculate integrity score
    scores = calculate_integrity_score(sim_matrix, n)

    # Step 4: AI detection heuristic
    ai_detection = estimate_ai_detection(chunks)

    # Step 5: Feature trends for visualization
    feature_trends = build_feature_trends(chunks)

    # Build clean chunk data for response (truncate text for JSON size)
    clean_chunks = []
    for c in chunks:
        clean_chunks.append({
            "id": c["id"],
            "text": c["text"][:500] + ("..." if len(c["text"]) > 500 else ""),
            "full_text": c["text"],
            "word_count": c["word_count"],
            "features": c["features"],
            "is_suspicious": c.get("is_suspicious", False),
            "avg_similarity": c.get("avg_similarity", 1.0),
            "suspicion_reasons": c.get("suspicion_reasons", []),
        })

    return {
        "integrity_score": scores["integrity_score"],
        "avg_similarity": scores["avg_similarity"],
        "consistency_score": scores["consistency_score"],
        "similarity_variance": scores["similarity_variance"],
        "num_chunks": n,
        "num_suspicious": len(suspicious),
        "similarity_matrix": sim_matrix,
        "suspicious_sections": suspicious,
        "ai_detection": ai_detection,
        "feature_trends": feature_trends,
        "chunks": clean_chunks,
    }
