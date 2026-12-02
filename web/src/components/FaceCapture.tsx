"use client";

import { useEffect, useRef, useState } from "react";
import styles from "@/app/page.module.css";

type Props = { busy: boolean; onCapture: (photo: Blob) => void; onCancel: () => void };

/**
 * A live front-camera preview and a "Take photo" button. Photos come from the
 * camera only, with no file picker, so a saved picture can't be used to check in.
 */
export default function FaceCapture({ busy, onCapture, onCancel }: Props) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let stream: MediaStream | null = null;
    let cancelled = false;
    if (!navigator.mediaDevices?.getUserMedia) {
      // Browsers only offer the camera on HTTPS pages or localhost.
      queueMicrotask(() => setError("This browser can't open the camera here. Use a secure (https) page."));
      return;
    }
    navigator.mediaDevices.getUserMedia({ video: { facingMode: "user", width: { ideal: 1280 } }, audio: false })
      .then(media => {
        if (cancelled) { media.getTracks().forEach(track => track.stop()); return; }
        stream = media;
        if (videoRef.current) videoRef.current.srcObject = media;
      })
      .catch((cause: unknown) => {
        if (cancelled) return;
        const denied = cause instanceof DOMException && cause.name === "NotAllowedError";
        setError(denied ? "Camera access was blocked. Allow it in your browser settings and try again." : "Could not open the camera.");
      });
    // Always turn the camera off when the preview closes.
    return () => { cancelled = true; stream?.getTracks().forEach(track => track.stop()); };
  }, []);

  function capture() {
    const video = videoRef.current;
    if (!video || !video.videoWidth) return;
    const canvas = document.createElement("canvas");
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    canvas.getContext("2d")?.drawImage(video, 0, 0);
    canvas.toBlob(blob => { if (blob) onCapture(blob); }, "image/jpeg", 0.9);
  }

  return <div className={styles.faceCapture}>
    {error ? <p className={styles.error} role="alert">{error}</p>
      : <video ref={videoRef} autoPlay playsInline muted onLoadedData={() => setReady(true)} aria-label="Camera preview" />}
    <p><small>Face the camera in good light, with only your face in view. The photo is checked and then discarded.</small></p>
    <div className={styles.faceCaptureActions}>
      <button className={styles.checkInButton} disabled={!ready || busy || Boolean(error)} onClick={capture} type="button">
        {busy ? "Checking…" : "Take photo"}
      </button>
      <button className={styles.secondaryButton} disabled={busy} onClick={onCancel} type="button">Cancel</button>
    </div>
  </div>;
}
