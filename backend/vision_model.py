"""Image description model (Florence-2 by default), loaded lazily once."""

import threading

from backend import config

_lock = threading.Lock()
_processor = None
_model = None


def _load():
    global _processor, _model
    if _model is None:
        with _lock:
            if _model is None:
                from transformers import AutoModelForCausalLM, AutoProcessor

                _processor = AutoProcessor.from_pretrained(config.VISION_MODEL, trust_remote_code=True)
                model = AutoModelForCausalLM.from_pretrained(config.VISION_MODEL, trust_remote_code=True)
                model.eval()
                _model = model
    return _processor, _model


def generate_image_description(image):
    import torch

    processor, model = _load()
    prompt = "<MORE_DETAILED_CAPTION>"
    inputs = processor(text=prompt, images=image.convert("RGB"), return_tensors="pt")
    with torch.no_grad():
        generated_ids = model.generate(
            input_ids=inputs["input_ids"],
            pixel_values=inputs["pixel_values"],
            max_new_tokens=256,
            do_sample=False,
        )
    return processor.batch_decode(generated_ids, skip_special_tokens=True)[0].strip()
