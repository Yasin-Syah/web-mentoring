import cv2
import numpy as np


def normalize_outdoor_lighting(image_bgr: np.ndarray) -> np.ndarray:
    """Normalize outdoor shadow & uneven lighting via LAB Morphological Background Division + CLAHE."""
    lab = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2LAB)
    l_chan, a_chan, b_chan = cv2.split(lab)

    # Morphological closing estimates paper background illumination without ink marks
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (35, 35))
    bg_illumination = cv2.morphologyEx(l_chan, cv2.MORPH_CLOSE, kernel)
    bg_safe = np.maximum(bg_illumination, 1).astype(np.uint8)

    l_norm = cv2.divide(l_chan, bg_safe, scale=255)
    clahe = cv2.createCLAHE(clipLimit=1.2, tileGridSize=(8, 8))
    l_clahe = clahe.apply(l_norm)

    merged_lab = cv2.merge((l_clahe, a_chan, b_chan))
    return cv2.cvtColor(merged_lab, cv2.COLOR_LAB2BGR)
