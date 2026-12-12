"""Employee enrollment, profile deletion, and face identification."""

from pathlib import Path

import numpy as np

from .config import (
    MATCH_THRESHOLD,
    MIN_ENROLLMENT_IMAGES,
    MIN_MATCH_MARGIN,
    MODEL_DATABASE,
    SUPPORTED_IMAGE_TYPES,
)
from .images import (
    FaceNotDetectedError,
    calculate_embedding,
    calculate_embedding_from_image,
    normalize,
)
from .models import load_models
from .profiles import load_database, save_database


def delete_employee_profile(employee_id: str) -> bool:
    database = load_database()
    if employee_id not in database:
        return False

    del database[employee_id]
    if database:
        save_database(database)
    else:
        MODEL_DATABASE.unlink(missing_ok=True)
    return True


def enroll_employee(image_directory: Path, employee_id: str) -> int:
    if not image_directory.is_dir():
        raise ValueError(f"Nie znaleziono folderu ze zdjęciami: {image_directory}")
    images = sorted(
        path for path in image_directory.iterdir()
        if path.is_file() and path.suffix.lower() in SUPPORTED_IMAGE_TYPES
    )
    if not images:
        raise ValueError(f"Brak zdjęć w folderze: {image_directory}")

    detector, recognizer = load_models()
    embeddings = []
    skipped_images = 0
    for image_path in images:
        try:
            embeddings.append(calculate_embedding(image_path, detector, recognizer))
        except FaceNotDetectedError:
            skipped_images += 1
    if len(embeddings) < MIN_ENROLLMENT_IMAGES:
        raise ValueError(
            f"Za mało zdjęć z wykrytą twarzą ({len(embeddings)}); "
            f"wymagane co najmniej {MIN_ENROLLMENT_IMAGES}."
        )
    if skipped_images:
        import sys

        print(
            f"Pominięto {skipped_images} zdjęć bez wykrytej twarzy.",
            file=sys.stderr,
        )

    employee_pattern = normalize(np.stack(embeddings).mean(axis=0))
    database = load_database()
    database[employee_id] = employee_pattern
    save_database(database)
    return len(embeddings)


def identify_frame(image: np.ndarray) -> dict[str, object]:
    database = load_database()
    if not database:
        return {
            "recognized": False,
            "employee_id": None,
            "similarity": None,
            "ambiguous": False,
            "margin": None,
            "threshold": MATCH_THRESHOLD,
        }

    detector, recognizer = load_models()
    embedding = calculate_embedding_from_image(image, detector, recognizer)
    identifiers = list(database)
    patterns = normalize(np.stack(list(database.values())))
    similarities = patterns @ embedding
    best_index = int(np.argmax(similarities))
    similarity = float(similarities[best_index])
    if len(similarities) > 1:
        second_best = float(np.partition(similarities, -2)[-2])
        margin = similarity - second_best
    else:
        margin = None
    ambiguous = (
        similarity >= MATCH_THRESHOLD
        and margin is not None
        and margin < MIN_MATCH_MARGIN
    )
    recognized = similarity >= MATCH_THRESHOLD and not ambiguous
    return {
        "recognized": recognized,
        "employee_id": identifiers[best_index] if recognized else None,
        "similarity": similarity,
        "ambiguous": ambiguous,
        "margin": margin,
        "threshold": MATCH_THRESHOLD,
    }
