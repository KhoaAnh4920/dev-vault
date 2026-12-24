import Form from "next/form";

type Props = { id: string; query?: string; autoFocus?: boolean };

export function SearchBox({ id, query = "", autoFocus = false }: Props) {
  return (
    <Form action="/search" role="search" className="search-box">
      <label htmlFor={id} className="visually-hidden">
        Tìm tin tức
      </label>
      <input
        id={id}
        name="q"
        type="search"
        className="input"
        placeholder="Tìm tin tức, có dấu hoặc không"
        defaultValue={query}
        maxLength={200}
        autoFocus={autoFocus}
        required
      />
    </Form>
  );
}
