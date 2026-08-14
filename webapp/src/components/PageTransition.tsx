import { motion } from "framer-motion";
import type { ReactNode } from "react";

/** Плавный slide/fade между шагами мастера (направление из стора). */
export function PageTransition({
  keyId,
  direction,
  children,
}: {
  keyId: string;
  direction: 1 | -1;
  children: ReactNode;
}) {
  return (
    <motion.div
      key={keyId}
      initial={{ opacity: 0, x: 24 * direction }}
      animate={{ opacity: 1, x: 0 }}
      exit={{ opacity: 0, x: -24 * direction }}
      transition={{ duration: 0.22, ease: "easeOut" }}
    >
      {children}
    </motion.div>
  );
}
