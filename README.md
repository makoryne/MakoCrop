# MakoCrop — Batch 1:1 Square Dataset Cropping Utility

**MakoCrop** is a lightweight, keyboard-driven Python GUI tool designed to streamline dataset curation for computer vision and deep learning projects. It allows you to interactively draw fixed **1:1 aspect-ratio bounding boxes** over raw images, queue multiple crops per image, and batch-export them as sequentially numbered PNG files directly into class-organized folders.

> Originally built to curate balanced, distortion-free training samples for the [**Hand-Drawn Geometric Shape Recognition & Detection**](https://github.com/makoryne/Hand-Drawn-Shape-Recognition) project.

---

## Key Features

* **Strict 1:1 Aspect Ratio Lock:** Every selection box is automatically constrained to a perfect square so objects are never stretched or distorted during resizing.
* **Multi-Box Queueing per Image:** Draw multiple bounding boxes on a single sheet/photo before exporting, drastically speeding up dataset collection from multi-object photos.
* **One-Key Batch Export:** Press a single shortcut key to crop, number (`<prefix>_001.png`, `<prefix>_002.png`, ...), and save all queued regions into the active class folder.
* **Leakage-Friendly Sheet Organization:** Supports grouping exported crops by source sheet/session ID, making it effortless to perform sheet-level train/validation/test splits without data leakage.
* **Undo / Box Management:** Easily remove accidental boxes or clear the queue on the current image before saving.

---

## Use Cases

* Preparing classification datasets from multi-sample sheets (hand-drawn shapes, digits, symbols, icons).
* Curating clean square crops for generative models (VAEs, GANs, Diffusion) where aspect-ratio consistency is critical.
* Rapidly extracting regions of interest (ROIs) from raw day/night camera photos.

---

## Installation

1. **Clone the repository:**
   ```bash
   git clone https://github.com/makoryne/MakoCrop.git
   cd MakoCrop
   ```

2. **Install required dependencies:**
   ```bash
   pip install opencv-python pillow numpy
   ```
   *(Note: If the GUI uses `tkinter`, it comes pre-installed with standard Python distributions on Windows and macOS. On Linux/Ubuntu, install it via `sudo apt-get install python3-tk` if needed.)*

---

## Quick Start & Workflow

1. **Run the application:**
   ```bash
   python main.py
   ```
   *(Update the script filename if your entry point is named differently, e.g., `makocrop.py`.)*

2. **Configure Input & Output:**
   * Select the source folder containing your raw photos.
   * Set the target class name / output directory (e.g., `circle`, `square`, `triangle`, `star`) and file prefix.

3. **Annotate & Queue Boxes:**
   * Click and drag on the image to draw a **1:1 square selection box**.
   * Repeat to queue as many samples as needed on the current image.

4. **Save & Advance:**
   * Trigger the save shortcut to export all queued crops as numbered PNGs and move to the next image.

---

## Example Output Structure

```text
cropped_dataset/
├── circle/
│   ├── 034_001.png
│   ├── 034_002.png
│   └── ...
├── square/
│   ├── 815_001.png
│   └── ...
├── triangle/
└── star/
```

---

## Related Project

* **Hand-Drawn Geometric Shape Recognition & Detection:** Full classification, Conditional VAE augmentation, and YOLOv8n detection pipeline built using datasets curated with MakoCrop — <https://github.com/makoryne/Hand-Drawn-Shape-Recognition>
