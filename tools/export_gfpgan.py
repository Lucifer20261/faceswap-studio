#!/usr/bin/env python3
import torch
from gfpgan import GFPGANer

OUT = "app/src/main/assets/models/gfpgan_1.4.onnx"
PTH = "experiments/pretrained_models/GFPGANv1.4.pth"


class Wrap(torch.nn.Module):
    def __init__(self, net):
        super().__init__()
        self.net = net

    def forward(self, x):
        out = self.net(x)
        if isinstance(out, (tuple, list)):
            out = out[0]
        return out


restorer = GFPGANer(model_path=PTH, upscale=1, arch="clean",
                    channel_multiplier=2, bg_upsampler=None)

net = restorer.gfpgan.eval()
m = Wrap(net).eval()

dummy = torch.randn(1, 3, 512, 512)

with torch.no_grad():
    y = m(dummy)
print("dry run ok", tuple(y.shape))

torch.onnx.export(
    m, dummy, OUT,
    input_names=["input"],
    output_names=["output"],
    opset_version=17,
    do_constant_folding=True,
    dynamo=False,
)
print("exported", OUT)