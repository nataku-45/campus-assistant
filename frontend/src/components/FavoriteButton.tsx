import type { ReactNode } from "react";
import { useFavorites } from "../context/FavoritesContext";
import { HeartIcon } from "./icons";

interface FavoriteButtonProps {
  eventId: string;
  size?: number;
  className?: string;
  /** Если задан — кнопка становится текстовой (например, в боковой карточке). */
  label?: string;
  children?: ReactNode;
}

export function FavoriteButton({
  eventId,
  size = 16,
  className = "fav-btn",
  label,
  children,
}: FavoriteButtonProps) {
  const { isFavorite, toggle } = useFavorites();
  const active = isFavorite(eventId);
  return (
    <button
      type="button"
      className={className}
      aria-pressed={active}
      aria-label={active ? "Убрать из избранного" : "Добавить в избранное"}
      title={active ? "Убрать из избранного" : "Добавить в избранное"}
      onClick={(clickEvent) => {
        clickEvent.preventDefault();
        clickEvent.stopPropagation();
        toggle(eventId);
      }}
    >
      <HeartIcon size={size} filled={active} />
      {label ? <span>{active ? "В избранном" : label}</span> : null}
      {children}
    </button>
  );
}
