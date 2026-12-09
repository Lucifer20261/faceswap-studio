#!/usr/bin/env python3
import torch, torch.nn as nn
from gfpgan import GFPGANer

class Wrap(nn.Module):
    def __init__(self, g):
        super().__init__()
        self.g = g
    def forward(self, x):
        return self.g(x)

m = Wrap(GFPGANer(model_path="experiments/pretrained_models/GFPGANv1.4.pth",
                  upscale=1, arch="clean", channel_multiplier=2).gfpgan).eval()
dummy = torch.randn(1, 3, 512, 512)
torch.onnx.export(m, dummy, "app/src/main/assets/models/gfpgan_1.4.onnx",
                  input_names=["input"], output_names=["output"],
                  opset_version=17, dynamic_axes={"input": {2: "h", 3: "w"}})
print("exported")
