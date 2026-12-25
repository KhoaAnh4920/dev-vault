"use client";

import { type ClipboardEvent, type DragEvent, useEffect, useRef, useState } from "react";
import type { ChatImage } from "@/lib/chat/types";
import { ApiError, uploadImage } from "@/lib/client-api";

export const IMAGE_TYPES = "image/jpeg,image/png,image/webp";
const MAX_IMAGES = 6;
const MAX_BYTES = 12_000_000;

export type Attachment = { key: number; preview: string; image: ChatImage | null };
export type Attachments = ReturnType<typeof useAttachments>;

const hasFiles = (event: DragEvent) => event.dataTransfer.types.includes("Files");

function problemOf(files: File[], room: number): string {
  if (files.some((file) => !IMAGE_TYPES.split(",").includes(file.type))) return "Chỉ nhận ảnh JPEG, PNG hoặc WebP.";
  if (files.some((file) => file.size > MAX_BYTES)) return "Mỗi ảnh tối đa 12MB.";
  return files.length > room ? `Tối đa ${MAX_IMAGES} ảnh mỗi lần gửi.` : "";
}

const uploadProblem = (error: unknown) =>
  error instanceof ApiError && error.status === 401 ? "Phiên đăng nhập đã hết hạn." : "Chưa tải được ảnh. Thử thêm lại.";

export function useAttachments() {
  const [items, setItems] = useState<Attachment[]>([]);
  const [problem, setProblem] = useState("");
  const [dropping, setDropping] = useState(false);
  const nextKey = useRef(1);
  const previews = useRef(new Set<string>());

  useEffect(() => {
    const urls = previews.current;
    return () => urls.forEach((url) => URL.revokeObjectURL(url));
  }, []);

  const drop = (key: number) => setItems((current) => current.filter((item) => item.key !== key));

  const upload = async (file: File) => {
    const key = nextKey.current++;
    const preview = URL.createObjectURL(file);
    previews.current.add(preview);
    setItems((current) => [...current, { key, preview, image: null }]);
    try {
      const { id, url } = await uploadImage(file);
      setItems((current) => current.map((item) => (item.key === key ? { ...item, image: { id, url } } : item)));
    } catch (error) {
      drop(key);
      setProblem(uploadProblem(error));
    }
  };

  const add = (files: File[]) => {
    const room = MAX_IMAGES - items.length;
    setProblem(problemOf(files, room));
    const accepted = files.filter((file) => IMAGE_TYPES.split(",").includes(file.type) && file.size <= MAX_BYTES);
    accepted.slice(0, room).forEach((file) => void upload(file));
  };

  const clear = () => {
    setItems([]);
    setProblem("");
  };

  const onPaste = (event: ClipboardEvent) => {
    const files = [...event.clipboardData.files].filter((file) => file.type.startsWith("image/"));
    if (!files.length || event.clipboardData.getData("text/plain")) return;
    event.preventDefault();
    add(files);
  };

  const dropZone = {
    onDragOver: (event: DragEvent) => {
      if (!hasFiles(event)) return;
      event.preventDefault();
      setDropping(true);
    },
    onDragLeave: (event: DragEvent) => {
      if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setDropping(false);
    },
    onDrop: (event: DragEvent) => {
      if (!hasFiles(event)) return;
      event.preventDefault();
      setDropping(false);
      add([...event.dataTransfer.files]);
    },
  };

  const uploading = items.some((item) => !item.image);
  return { items, problem, dropping, uploading, add, drop, clear, onPaste, dropZone };
}
