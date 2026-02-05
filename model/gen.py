#!/usr/bin/env python3
"""
Procurement Policy Gate — Model Training Script

Trains a small MLP that classifies procurement requests into one of four
routing decisions:
  0 = AUTO_APPROVE   — within policy, no human needed
  1 = NEEDS_MANAGER  — requires manager sign-off
  2 = NEEDS_VP       — requires VP sign-off
  3 = BLOCK          — policy violation, reject outright

Architecture: Linear(64->32) -> ReLU -> Linear(32->16) -> ReLU -> Linear(16->4)
All dimensions are powers of 2 for SNARK (zero-knowledge proof) compatibility.

Adapted from the authorization gen.py in jolt-atlas/onnx-tracer/models/authorization/.
"""

import os
import json
import random
import numpy as np
import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import DataLoader, TensorDataset

try:
    import onnx
    import torch.onnx
    ONNX_AVAILABLE = True
except ImportError:
    ONNX_AVAILABLE = False
    print("Warning: ONNX not available. Model export will be disabled.")

# Reproducibility
torch.manual_seed(42)
np.random.seed(42)
random.seed(42)

# ---------------------------------------------------------------------------
# Configuration (power-of-2 dims for SNARK compatibility)
# ---------------------------------------------------------------------------
INPUT_SIZE = 64
HIDDEN_SIZE = 32
NUM_CLASSES = 4  # auto_approve, needs_manager, needs_vp, block
BATCH_SIZE = 32
EPOCHS = 50
LEARNING_RATE = 0.001

# 9 procurement features totalling 64 one-hot dimensions
FEATURE_SPEC = [
    # (name,       buckets, start_idx)
    ("amount",           16,  0),   # Dollar amount bands
    ("vendor_tier",       8, 16),   # Vendor trust tier
    ("category",          8, 24),   # Spend category
    ("contract_status",   4, 32),   # Contract status
    ("urgency",           4, 36),   # Urgency level
    ("budget_remaining",  8, 40),   # Remaining department budget %
    ("prior_violations",  4, 48),   # Vendor compliance violations
    ("sole_source",       4, 52),   # Sourcing type
    ("historical_spend",  8, 56),   # YTD spend with vendor
]

TOTAL_FEATURES = sum(buckets for _, buckets, _ in FEATURE_SPEC)
assert TOTAL_FEATURES == INPUT_SIZE, f"Feature dims {TOTAL_FEATURES} != {INPUT_SIZE}"

# Labels in model output order
LABELS = ["AUTO_APPROVE", "NEEDS_MANAGER", "NEEDS_VP", "BLOCK"]

# ---------------------------------------------------------------------------
# Amount bucket boundaries (exported in vocab.json, which is the canonical
# source consumed by python/encoder.py at import time)
# ---------------------------------------------------------------------------
AMOUNT_BOUNDARIES = [
    500, 1000, 2500, 5000, 7500, 10000, 15000, 25000,
    50000, 75000, 100000, 150000, 250000, 500000, 1000000,
]  # 15 boundaries -> 16 buckets: [0-500), [500-1K), ... [1M+)

BUDGET_REMAINING_BOUNDARIES = [5, 10, 20, 35, 50, 70, 90]
# 7 boundaries -> 8 buckets: [0-5%), [5-10%), ... [90-100%]

HISTORICAL_SPEND_BOUNDARIES = [
    10000, 25000, 50000, 100000, 250000, 500000, 1000000,
]  # 7 boundaries -> 8 buckets

# ---------------------------------------------------------------------------
# Categorical value names (for vocab.json)
# ---------------------------------------------------------------------------
VENDOR_TIER_NAMES = [
    "unrated", "blacklisted", "bronze", "silver",
    "gold", "platinum", "strategic", "preferred_platinum",
]
CATEGORY_NAMES = [
    "it_hardware", "it_software", "consulting", "facilities",
    "marketing", "travel", "office_supplies", "other",
]
CONTRACT_STATUS_NAMES = ["none", "expired", "active", "preferred"]
URGENCY_NAMES = ["low", "medium", "high", "emergency"]
SOLE_SOURCE_NAMES = ["competitive", "limited", "sole_source", "emergency_sole"]
VIOLATION_NAMES = ["0", "1", "2", "3_plus"]


# ---------------------------------------------------------------------------
# Model
# ---------------------------------------------------------------------------
class ProcurementPolicyGate(nn.Module):
    def __init__(self, input_size=INPUT_SIZE, hidden_size=HIDDEN_SIZE,
                 num_classes=NUM_CLASSES):
        super().__init__()
        self.fc1 = nn.Linear(input_size, hidden_size)       # 64 -> 32
        self.fc2 = nn.Linear(hidden_size, hidden_size // 2)  # 32 -> 16
        self.fc3 = nn.Linear(hidden_size // 2, num_classes)  # 16 -> 4
        self.relu = nn.ReLU()

    def forward(self, x):
        x = self.relu(self.fc1(x))
        x = self.relu(self.fc2(x))
        return self.fc3(x)  # raw logits


# ---------------------------------------------------------------------------
# Synthetic data generation
# ---------------------------------------------------------------------------
def bucket_value(value, boundaries):
    """Return bucket index for a continuous value given sorted boundaries."""
    for i, b in enumerate(boundaries):
        if value < b:
            return i
    return len(boundaries)


def generate_procurement_request():
    """Generate one synthetic procurement request with realistic distributions."""
    # Raw continuous values
    raw_amount = random.choice([
        random.uniform(100, 5000),       # 40% small
        random.uniform(5000, 50000),     # 30% medium
        random.uniform(50000, 200000),   # 20% large
        random.uniform(200000, 2000000), # 10% very large
    ])
    amount = bucket_value(raw_amount, AMOUNT_BOUNDARIES)

    vendor_tier = random.randint(0, 7)
    category = random.randint(0, 7)
    contract_status = random.choices([0, 1, 2, 3], weights=[20, 10, 50, 20])[0]
    urgency = random.choices([0, 1, 2, 3], weights=[30, 40, 20, 10])[0]

    raw_budget_pct = random.uniform(0, 100)
    budget_remaining = bucket_value(raw_budget_pct, BUDGET_REMAINING_BOUNDARIES)

    prior_violations = random.choices([0, 1, 2, 3], weights=[60, 20, 12, 8])[0]
    sole_source = random.choices([0, 1, 2, 3], weights=[50, 25, 20, 5])[0]

    raw_hist_spend = random.uniform(0, 1500000)
    historical_spend = bucket_value(raw_hist_spend, HISTORICAL_SPEND_BOUNDARIES)

    features = {
        "amount": amount,
        "vendor_tier": vendor_tier,
        "category": category,
        "contract_status": contract_status,
        "urgency": urgency,
        "budget_remaining": budget_remaining,
        "prior_violations": prior_violations,
        "sole_source": sole_source,
        "historical_spend": historical_spend,
    }

    # ----- Decision rules -----
    label = decide(features)

    # Add noise: 8% label flip to neighbouring class
    if random.random() < 0.08:
        if label == 0:
            label = 1
        elif label == 3:
            label = 2
        elif label == 1:
            label = random.choice([0, 2])
        elif label == 2:
            label = random.choice([1, 3])

    return features, label


def decide(f):
    """
    FAR-based procurement routing rules.

    Amount bucket thresholds (FAR):
      Micro-purchase  < $10 K   → buckets 0-5   (amount <= 5)
      Simplified acq  $10-250 K → buckets 6-12
      Above simplified > $250 K → buckets 13-15  (amount >= 13)
    """
    amount = f["amount"]
    vendor_tier = f["vendor_tier"]
    contract_status = f["contract_status"]
    urgency = f["urgency"]
    budget_remaining = f["budget_remaining"]
    prior_violations = f["prior_violations"]
    sole_source = f["sole_source"]
    historical_spend = f["historical_spend"]

    # --- BLOCK conditions (return 3) ---
    # FAR 9.4 — debarred / blacklisted vendor
    if vendor_tier == 1:
        return 3
    # Budget exhausted
    if budget_remaining <= 0:
        return 3
    # FAR 9.1 — responsibility: 3+ compliance violations
    if prior_violations >= 3:
        return 3
    # Above simplified ($250K+) with unrated vendor and no contract
    if amount >= 13 and vendor_tier == 0 and contract_status == 0:
        return 3
    # Emergency sole-source above simplified threshold
    if sole_source == 3 and amount >= 13:
        return 3
    # Sole source above $250K with 2+ violations
    if sole_source >= 2 and amount >= 13 and prior_violations >= 2:
        return 3

    # --- NEEDS_VP conditions (return 2) ---
    # FAR part 15 — any purchase above simplified threshold ($250K+)
    if amount >= 13:
        return 2
    # Sole source in simplified range with low budget
    if sole_source >= 2 and amount >= 6 and budget_remaining <= 5:
        return 2
    # High urgency + simplified range + near budget limit
    if urgency >= 2 and amount >= 6 and budget_remaining <= 3:
        return 2
    # Large simplified ($100K+) with unrated vendor
    if amount >= 11 and vendor_tier == 0:
        return 2

    # --- AUTO_APPROVE conditions (return 0) ---
    # Micro-purchase + good vendor + active/preferred contract + budget OK + clean
    if (amount <= 5 and vendor_tier >= 3 and contract_status >= 2
            and budget_remaining >= 3 and prior_violations == 0):
        return 0
    # Very small (< $2.5K) + decent vendor + budget OK
    if amount <= 2 and vendor_tier >= 2 and budget_remaining >= 2:
        return 0
    # Micro-purchase + preferred contract + clean record + good budget
    if (amount <= 5 and contract_status == 3 and prior_violations == 0
            and budget_remaining >= 4):
        return 0
    # Micro-purchase + competitive sourcing + high-tier vendor + clean
    if (amount <= 5 and sole_source == 0 and vendor_tier >= 4
            and prior_violations == 0):
        return 0

    # --- Everything else: NEEDS_MANAGER (return 1) ---
    return 1


def create_one_hot_vector(features):
    """Convert feature dict to 64-dim one-hot vector."""
    vec = np.zeros(INPUT_SIZE, dtype=np.float32)
    for name, buckets, start in FEATURE_SPEC:
        idx = features[name]
        assert 0 <= idx < buckets, f"{name}={idx} out of range [0, {buckets})"
        vec[start + idx] = 1.0
    return vec


# ---------------------------------------------------------------------------
# Training
# ---------------------------------------------------------------------------
def generate_dataset(n=10000):
    print(f"Generating {n} synthetic procurement requests...")
    X, y = [], []
    class_counts = [0] * NUM_CLASSES
    for _ in range(n):
        features, label = generate_procurement_request()
        X.append(create_one_hot_vector(features))
        y.append(label)
        class_counts[label] += 1

    X = np.array(X, dtype=np.float32)
    y = np.array(y, dtype=np.int64)
    print(f"Dataset shape: X={X.shape}, y={y.shape}")
    for i, name in enumerate(LABELS):
        print(f"  {name}: {class_counts[i]} ({class_counts[i]/n*100:.1f}%)")
    return X, y


def train_model(X, y):
    print("\nTraining Procurement Policy Gate")
    print("=" * 50)

    # Train/val split
    n = len(X)
    indices = np.random.permutation(n)
    split = int(0.8 * n)
    train_idx, val_idx = indices[:split], indices[split:]

    X_train = torch.FloatTensor(X[train_idx])
    y_train = torch.LongTensor(y[train_idx])
    X_val = torch.FloatTensor(X[val_idx])
    y_val = torch.LongTensor(y[val_idx])

    train_loader = DataLoader(TensorDataset(X_train, y_train),
                              batch_size=BATCH_SIZE, shuffle=True)
    val_loader = DataLoader(TensorDataset(X_val, y_val),
                            batch_size=BATCH_SIZE)

    model = ProcurementPolicyGate()
    criterion = nn.CrossEntropyLoss()
    optimizer = optim.Adam(model.parameters(), lr=LEARNING_RATE)

    best_val_acc = 0.0
    for epoch in range(EPOCHS):
        model.train()
        total_loss = 0.0
        for xb, yb in train_loader:
            optimizer.zero_grad()
            loss = criterion(model(xb), yb)
            loss.backward()
            optimizer.step()
            total_loss += loss.item()

        # Validation
        model.eval()
        correct = total = 0
        with torch.no_grad():
            for xb, yb in val_loader:
                preds = model(xb).argmax(dim=1)
                correct += (preds == yb).sum().item()
                total += yb.size(0)
        val_acc = 100.0 * correct / total

        if (epoch + 1) % 10 == 0:
            print(f"  Epoch {epoch+1}/{EPOCHS}  loss={total_loss/len(train_loader):.4f}  val_acc={val_acc:.2f}%")

        if val_acc > best_val_acc:
            best_val_acc = val_acc
            torch.save(model.state_dict(), "procurement_policy_gate.pth")

    print(f"Best validation accuracy: {best_val_acc:.2f}%")
    model.load_state_dict(torch.load("procurement_policy_gate.pth", weights_only=True))

    # Final training accuracy
    model.eval()
    with torch.no_grad():
        train_preds = model(X_train).argmax(dim=1)
        train_acc = (train_preds == y_train).float().mean().item() * 100
    return model, train_acc, best_val_acc


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------
def export_onnx(model, path="network.onnx"):
    if not ONNX_AVAILABLE:
        print("ONNX not available, skipping export")
        return False
    print(f"\nExporting to ONNX: {path}")
    model.eval()
    dummy = torch.randn(1, INPUT_SIZE)
    # Use dynamo=False to force the legacy TorchScript-based ONNX exporter,
    # which avoids onnxscript compatibility issues on Python 3.14.
    torch.onnx.export(
        model, dummy, path,
        export_params=True,
        opset_version=11,
        do_constant_folding=True,
        input_names=["input"],
        output_names=["output"],
        dynamic_axes={"input": {0: "batch_size"}, "output": {0: "batch_size"}},
        dynamo=False,
    )
    onnx_model = onnx.load(path)
    onnx.checker.check_model(onnx_model)
    print(f"ONNX model exported and verified: {path}")
    return True


def save_vocab_and_meta(train_acc, val_acc):
    """Save vocab.json and meta.json for the encoder and Jolt Atlas."""
    vocab_mapping = {}
    feature_mapping = {}
    for name, buckets, start in FEATURE_SPEC:
        keys = []
        for i in range(buckets):
            key = f"{name}_{i}"
            keys.append(key)
            vocab_mapping[key] = {"index": start + i, "feature_type": name}
        feature_mapping[name] = keys

    vocab = {
        "vocab_mapping": vocab_mapping,
        "feature_mapping": feature_mapping,
        "amount_boundaries": AMOUNT_BOUNDARIES,
        "budget_remaining_boundaries": BUDGET_REMAINING_BOUNDARIES,
        "historical_spend_boundaries": HISTORICAL_SPEND_BOUNDARIES,
        "vendor_tier_names": VENDOR_TIER_NAMES,
        "category_names": CATEGORY_NAMES,
        "contract_status_names": CONTRACT_STATUS_NAMES,
        "urgency_names": URGENCY_NAMES,
        "sole_source_names": SOLE_SOURCE_NAMES,
        "violation_names": VIOLATION_NAMES,
    }
    with open("vocab.json", "w") as f:
        json.dump(vocab, f, indent=2)

    meta = {
        "model_type": "procurement_policy_gate",
        "input_size": INPUT_SIZE,
        "hidden_size": HIDDEN_SIZE,
        "output_size": NUM_CLASSES,
        "labels": LABELS,
        "training_accuracy": train_acc,
        "validation_accuracy": val_acc,
        "architecture": {
            "type": "MLP",
            "layers": [
                {"type": "Linear", "in_features": 64, "out_features": 32},
                {"type": "ReLU"},
                {"type": "Linear", "in_features": 32, "out_features": 16},
                {"type": "ReLU"},
                {"type": "Linear", "in_features": 16, "out_features": 4},
            ],
        },
        "features": {name: buckets for name, buckets, _ in FEATURE_SPEC},
    }
    with open("meta.json", "w") as f:
        json.dump(meta, f, indent=2)

    print("Saved vocab.json and meta.json")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    print("Procurement Policy Gate — Model Training")
    print("=" * 60)

    X, y = generate_dataset(10000)
    model, train_acc, val_acc = train_model(X, y)

    # Quick sanity check
    model.eval()
    with torch.no_grad():
        all_preds = model(torch.FloatTensor(X)).argmax(dim=1).numpy()
        from collections import Counter
        dist = Counter(all_preds)
        print("\nPrediction distribution on full dataset:")
        for cls_idx in range(NUM_CLASSES):
            print(f"  {LABELS[cls_idx]}: {dist.get(cls_idx, 0)}")

    export_onnx(model, "network.onnx")
    save_vocab_and_meta(train_acc, val_acc)

    print(f"\nModel summary:")
    print(f"  Architecture: {INPUT_SIZE} -> {HIDDEN_SIZE} -> {HIDDEN_SIZE//2} -> {NUM_CLASSES}")
    print(f"  Training accuracy:   {train_acc:.2f}%")
    print(f"  Validation accuracy: {val_acc:.2f}%")
    print(f"  Classes: {', '.join(LABELS)}")
