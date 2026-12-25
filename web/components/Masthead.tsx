import Link from "next/link";
import { dateLine } from "@/lib/format";
import type { Weather } from "@/lib/types";
import { AccountMenu } from "./AccountMenu";
import { AskButton } from "./chat/AskButton";
import { BrandMark, Cloud, Moon, Rain, Sun } from "./Icons";
import { LoginLink } from "./LoginLink";
import { MastheadSearch } from "./MastheadSearch";
import { NavLinks } from "./NavLinks";
import { ThemeToggle } from "./ThemeToggle";

function WeatherIcon({ weather }: { weather: Weather }) {
  if (weather.weather_code >= 51) return <Rain />;
  if (weather.weather_code >= 2) return <Cloud />;
  return weather.is_day ? <Sun /> : <Moon />;
}

function WeatherLine({ weather }: { weather: Weather | null }) {
  if (!weather) return <span>TP.HCM</span>;
  return (
    <span className="weather">
      <WeatherIcon weather={weather} />
      <span>
        TP.HCM · <b>{Math.round(weather.temp_c)}°C</b> · {weather.label_vi}
      </span>
    </span>
  );
}

export function Masthead({ weather }: { weather: Weather | null }) {
  return (
    <header className="masthead">
      <div className="masthead-top">
        <div className="container">
          <span>{dateLine(new Date())}</span>
          <WeatherLine weather={weather} />
        </div>
      </div>
      <div className="masthead-main">
        <div className="container">
          <Link href="/" className="brand">
            <span className="brand-mark">
              <BrandMark />
            </span>
            Dev Vault
          </Link>
          <NavLinks />
          <div className="tools">
            <MastheadSearch />
            <AskButton variant="masthead" />
            <ThemeToggle />
            <LoginLink />
            <AccountMenu />
          </div>
        </div>
      </div>
    </header>
  );
}
