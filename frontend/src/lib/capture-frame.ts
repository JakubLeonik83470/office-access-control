export function captureFrame(video: HTMLVideoElement): Promise<string> {
  if (video.videoWidth <= 0 || video.videoHeight <= 0) {
    return Promise.reject(new Error("Kamera nie udostępniła jeszcze obrazu."));
  }

  const canvas = document.createElement("canvas");
  const scale = Math.min(1, 480 / video.videoWidth);
  canvas.width = Math.round(video.videoWidth * scale);
  canvas.height = Math.round(video.videoHeight * scale);
  const context = canvas.getContext("2d");
  if (!context) {
    return Promise.reject(new Error("Nie udało się przygotować obrazu z kamery."));
  }
  context.drawImage(video, 0, 0, canvas.width, canvas.height);

  return new Promise((resolve, reject) => {
    canvas.toBlob((blob) => {
      if (!blob) {
        reject(new Error("Nie udało się odczytać obrazu z kamery."));
        return;
      }
      const reader = new FileReader();
      reader.onload = () => {
        if (typeof reader.result !== "string") {
          reject(new Error("Nie udało się zakodować obrazu z kamery."));
          return;
        }
        resolve(reader.result.split(",", 2)[1]);
      };
      reader.onerror = () => reject(new Error("Nie udało się odczytać obrazu z kamery."));
      reader.readAsDataURL(blob);
    }, "image/jpeg", 0.72);
  });
}
