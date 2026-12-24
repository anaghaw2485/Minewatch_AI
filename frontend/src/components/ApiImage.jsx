import { useEffect, useState } from "react";
import { requestFile } from "../api";

// An <img> cannot send the login, so fetch the picture and show it from memory.
export default function ApiImage({ url, alt, className = "" }) {
  const [loaded, setLoaded] = useState({});

  useEffect(() => {
    let active = true;
    let source;
    requestFile(url)
      .then(blob => {
        if (!active) return;
        source = URL.createObjectURL(blob);
        setLoaded({ url, source });
      })
      .catch(() => active && setLoaded({ url, failed: true }));
    return () => {
      active = false;
      if (source) URL.revokeObjectURL(source);
    };
  }, [url]);

  if (loaded.url === url && loaded.source) {
    return <img src={loaded.source} alt={alt} className={className} />;
  }
  return (
    <div className={`flex items-center justify-center text-sm text-slate-500 ${className}`}>
      {loaded.url === url && loaded.failed ? "Image could not be loaded." : "Loading image..."}
    </div>
  );
}
