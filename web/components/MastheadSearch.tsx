"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Search } from "./Icons";
import { SearchBox } from "./SearchBox";

export function MastheadSearch() {
  if (usePathname() === "/search") return null;
  return (
    <>
      <div className="masthead-search">
        <SearchBox id="masthead-q" />
      </div>
      <Link href="/search" className="icon-button masthead-search-link" aria-label="Tìm tin tức">
        <Search />
      </Link>
    </>
  );
}
