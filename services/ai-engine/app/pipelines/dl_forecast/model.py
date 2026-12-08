import torch
import torch.nn as nn
import torch.nn.functional as F


class TemporalAttention(nn.Module):
    def __init__(self, hidden_dim: int):
        super().__init__()
        self.attn = nn.Linear(hidden_dim, 1)

    def forward(self, gru_out: torch.Tensor, mask: torch.Tensor):
        # gru_out: [B, T, H], mask: [B, T] (1.0 valid, 0.0 padding)
        scores = self.attn(gru_out).squeeze(-1)  # [B, T]
        scores = scores.masked_fill(mask == 0, -1e9)
        weights = F.softmax(scores, dim=-1)      # [B, T]
        context = torch.bmm(weights.unsqueeze(1), gru_out).squeeze(1)  # [B, H]
        return context, weights


class MultiTaskMentoringGRU(nn.Module):
    def __init__(self, input_dim: int = 7, hidden_dim: int = 32, dropout: float = 0.3):
        super().__init__()
        self.gru = nn.GRU(
            input_size=input_dim,
            hidden_size=hidden_dim,
            num_layers=1,
            batch_first=True,
        )
        self.attention = TemporalAttention(hidden_dim)
        self.dropout = nn.Dropout(dropout)
        self.shared_fc = nn.Sequential(
            nn.Linear(hidden_dim, hidden_dim),
            nn.ReLU(),
            nn.Dropout(dropout),
        )
        # Head 1: Prediksi persentase amalan pekan depan (0.0 - 1.0)
        self.reg_head = nn.Linear(hidden_dim, 1)
        # Head 2: Klasifikasi risiko (0=Stabil, 1=Waspada, 2=Risiko Penurunan)
        self.cls_head = nn.Linear(hidden_dim, 3)

    def forward(self, x: torch.Tensor):
        mask = x[:, :, -1]  # fitur terakhir adalah mask_flag
        gru_out, _ = self.gru(x)
        context, attn_weights = self.attention(gru_out, mask)
        h = self.shared_fc(self.dropout(context))

        pred_pct = torch.sigmoid(self.reg_head(h)).squeeze(-1)
        risk_logits = self.cls_head(h)
        return pred_pct, risk_logits, attn_weights
