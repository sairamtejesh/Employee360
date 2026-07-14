import { FolderKanban } from "lucide-react";

export default function ProjectIcon({ project, size = "md" }) {
  const sizes = {
    sm: "h-10 w-10",
    md: "h-12 w-12",
    lg: "h-16 w-16",
  };
  const iconSize = size === "lg" ? 26 : size === "sm" ? 18 : 22;
  const label = project?.name || project?.code || "Project";
  const initial = (project?.code || project?.name || "P").trim().charAt(0).toUpperCase();

  return (
    <span className={`${sizes[size] || sizes.md} inline-flex shrink-0 overflow-hidden rounded-md border border-line bg-brand/10 text-brand shadow-sm`}>
      {project?.image_url ? (
        <img src={project.image_url} alt={`${label} icon`} className="h-full w-full object-cover" />
      ) : (
        <span className="flex h-full w-full items-center justify-center">
          {initial ? <span className="text-sm font-black">{initial}</span> : <FolderKanban size={iconSize} />}
        </span>
      )}
    </span>
  );
}
