import { useRef, useState } from "react";
import type { DocumentInfo } from "../types";

interface Props {
  docs: DocumentInfo[];
  onUpload: (file: File) => Promise<void>;
  onDelete: (filename: string) => Promise<void>;
}

export default function DocumentUploader({ docs, onUpload, onDelete }: Props) {
  const fileRef = useRef<HTMLInputElement>(null);
  const [uploading, setUploading] = useState(false);

  const handleFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    try {
      await onUpload(file);
    } finally {
      setUploading(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  };

  return (
    <div className="doc-uploader">
      <h4>Documents</h4>
      <label className="btn btn-upload">
        {uploading ? "Uploading..." : "Upload PDF"}
        <input
          ref={fileRef}
          type="file"
          accept=".pdf"
          onChange={handleFile}
          disabled={uploading}
          hidden
        />
      </label>

      {docs.length > 0 && (
        <ul className="doc-list">
          {docs.map((d) => (
            <li key={d.filename} className="doc-item">
              <span className="doc-name">{d.filename}</span>
              <span className="doc-meta">{d.pages}p / {d.chunks} chunks</span>
              <button className="btn-icon btn-delete" onClick={() => onDelete(d.filename)} title="Delete">
                &times;
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
