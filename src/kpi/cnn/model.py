"""A small CNN in the style of Jiang, Kelly & Xiu (2023, JF) for 3 x 16 x 30 belief-path images (Step 8c-8d).

Two blocks of [5x3 convolution -> batch norm -> leaky ReLU -> max-pool], then dropout and two linear heads:
  class head       3 logits: will the outcome land in the lower quarter, the middle half or the upper quarter
                   of the crowd's own distribution?
  regression head  the PIT u itself, through a sigmoid.
The log of the market's lifetime (hours) is appended to the flattened features, because the 30 columns are
slices of the lifetime and not calendar days.

Comparison with the JKX 20-day baseline, checked against the paper's appendix on 16 Nov 2026 (the details below were supplied
from the paper; they could not be fetched automatically). SAME: 5x3 kernels, batch norm, leaky ReLU with slope 0.01, dropout 0.5,
batch size 128, Adam, an ensemble of 5 networks with averaged probabilities. DIFFERENT, and why (docs/review_m9.md, I9):
  blocks and filters  2 blocks of 32 / 64 filters, JKX 3 blocks of 64 / 128 / 256: the pre-registered choice for a few thousand images
                      instead of millions (plan, M8 pre-specification); not tuned.
  stride, dilation    none; JKX use vertical stride 3 and dilation 2 on 64 x 60 images. Ours are 16 x 30: they would leave no rows.
  pooling             (2,1) then (2,2); JKX (2,1) in every block. The second pool halves the 30 time columns (64 x 4 x 15 =
                      3,840 features into the heads); chosen before the paper was read.
  heads               class + PIT heads and the lifetime input; JKX one fully connected layer with softmax.
  initialisation      PyTorch default (Kaiming uniform); JKX Xavier. Not a deliberate choice, never tested.
  learning rate       1e-3; JKX 1e-5 (with millions of images). Pre-registered, not tuned.
  early stopping      validation loss, patience 5, best weights restored; JKX stop after 2 epochs without improvement.
  split               by TIME (train before 1 Jun 2026, validation June-July, test after 31 Jul); JKX a random 70 / 30 split. Time
                      splits are mandatory here (hard rule 2): markets of the same week share shocks and a random split would leak them.
So this is not a replication; results are described as "a small CNN in the style of JKX".
"""
import numpy as np
import torch
from torch import nn


class BeliefCNN(nn.Module):
    def __init__(self, dropout=0.5, channels=3):
        super().__init__()

        def block(c_in, c_out, pool):
            return nn.Sequential(nn.Conv2d(c_in, c_out, kernel_size=(5, 3), padding=(2, 1)), nn.BatchNorm2d(c_out), nn.LeakyReLU(0.01), nn.MaxPool2d(pool))

        self.conv = nn.Sequential(block(channels, 32, (2, 1)), block(32, 64, (2, 2)))        # 3x16x30 -> 32x8x30 -> 64x4x15
        self.drop = nn.Dropout(dropout)
        self.class_head = nn.Linear(64 * 4 * 15 + 1, 3)
        self.u_head = nn.Linear(64 * 4 * 15 + 1, 1)

    def forward(self, image, log_life):
        f = torch.cat([self.conv(image).flatten(1), log_life[:, None]], dim=1)
        f = self.drop(f)
        return self.class_head(f), torch.sigmoid(self.u_head(f)).squeeze(1)


def tensors(images, life_h, labels=None, u=None, device="cpu"):
    x = [torch.as_tensor(images, dtype=torch.float32), torch.log(torch.as_tensor(np.asarray(life_h), dtype=torch.float32).clamp(min=1e-3))]
    if labels is not None:
        x += [torch.as_tensor(np.asarray(labels), dtype=torch.long), torch.as_tensor(np.asarray(u), dtype=torch.float32)]
    return [t.to(device) for t in x]


def loss_fn(model, batch):
    """Cross-entropy on the class + squared error on u (equal weights)."""
    image, life, label, u = batch
    logits, u_hat = model(image, life)
    return nn.functional.cross_entropy(logits, label) + nn.functional.mse_loss(u_hat, u)


def fit(model, train, val=None, epochs=50, lr=1e-3, batch_size=128, patience=5, head_only=False, seed=0):
    """Adam. With `val`: early stopping on the validation loss (best weights restored). Without: exactly
    `epochs` epochs. head_only=True freezes the convolutional blocks (fine-tuning). Returns the epoch log."""
    torch.manual_seed(seed)
    for p in model.conv.parameters():
        p.requires_grad = not head_only
    opt = torch.optim.Adam([p for p in model.parameters() if p.requires_grad], lr=lr)
    n, best, best_state, bad, log = len(train[0]), np.inf, None, 0, []
    for epoch in range(epochs):
        model.train()
        if head_only:
            model.conv.eval()                                    # frozen blocks keep their batch-norm statistics
        order = torch.randperm(n, device=train[0].device)
        for i in range(0, n, batch_size):
            idx = order[i:i + batch_size]
            if len(idx) < 2:
                continue
            opt.zero_grad()
            loss_fn(model, [t[idx] for t in train]).backward()
            opt.step()
        if val is None:
            continue
        model.eval()
        with torch.no_grad():
            v = float(loss_fn(model, val))
        log.append(v)
        if v < best - 1e-4:
            best, best_state, bad = v, {k: t.clone() for k, t in model.state_dict().items()}, 0
        else:
            bad += 1
            if bad >= patience:
                break
    if best_state is not None:
        model.load_state_dict(best_state)
    return log


def predict(model, images, life_h, device="cpu"):
    """(class probabilities [n, 3], predicted u [n]) as numpy arrays."""
    model.eval()
    with torch.no_grad():
        logits, u = model(*tensors(images, life_h, device=device))
    return torch.softmax(logits, 1).cpu().numpy(), u.cpu().numpy()


def predict_logits(model, images, life_h, device="cpu"):
    """Raw class logits [n, 3] as a numpy array (for temperature scaling)."""
    model.eval()
    with torch.no_grad():
        return model(*tensors(images, life_h, device=device))[0].cpu().numpy()


def fit_temperature(logits, labels):
    """The scalar T > 0 that minimises the log score of softmax(logits / T) on (validation) data."""
    from scipy.optimize import minimize_scalar
    z, y = np.asarray(logits, float), np.asarray(labels)

    def nll(log_t):
        a = z / np.exp(log_t)
        return float((np.log(np.exp(a - a.max(1, keepdims=True)).sum(1)) + a.max(1) - a[np.arange(len(y)), y]).mean())
    return float(np.exp(minimize_scalar(nll, bounds=(-3, 3), method="bounded").x))


def softmax(logits, t=1.0):
    a = np.asarray(logits, float) / t
    e = np.exp(a - a.max(1, keepdims=True))
    return e / e.sum(1, keepdims=True)


def grad_cam(model, image, life_h, target, device="cpu"):
    """Grad-CAM map [16, 30] for one image: which regions of the last convolutional layer push the logit of
    class `target` up. Weights = mean gradient per filter; map = ReLU(weighted sum of the filters), resized."""
    model.eval()
    x, life = tensors(image[None], [life_h], device=device)
    x.requires_grad_(True)                                       # so gradients flow even when the blocks are frozen
    act = model.conv[1][:3](model.conv[0](x))                    # activations of block 2 before pooling: [1, 64, 8, 30]
    act.retain_grad()
    f = torch.cat([model.conv[1][3](act).flatten(1), life[:, None]], dim=1)
    model.class_head(f)[0, target].backward()
    cam = torch.relu((act.grad.mean(dim=(2, 3), keepdim=True) * act).sum(1, keepdim=True))
    cam = nn.functional.interpolate(cam, size=(16, 30), mode="bilinear", align_corners=False)[0, 0]
    return (cam / cam.max().clamp(min=1e-9)).detach().cpu().numpy()
