import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { SearchIcon } from "./icons";

export function SearchForm() {
  const navigate = useNavigate();
  const [value, setValue] = useState("");

  return (
    <form
      className="topbar-search"
      role="search"
      onSubmit={(event) => {
        event.preventDefault();
        const query = value.trim();
        navigate(query ? `/catalog?scope=all&q=${encodeURIComponent(query)}` : "/catalog?scope=all");
      }}
    >
      <span className="topbar-search-icon">
        <SearchIcon size={16} />
      </span>
      <label className="visually-hidden" htmlFor="global-search">
        Поиск мероприятий
      </label>
      <input
        id="global-search"
        className="input"
        type="search"
        maxLength={120}
        placeholder="Поиск мероприятий"
        value={value}
        onChange={(event) => setValue(event.target.value)}
      />
    </form>
  );
}
