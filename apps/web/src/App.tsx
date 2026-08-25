import { useEffect, useState } from "react";

import { getHealth, type HealthResponse } from "./api/health";

type HealthState =
  | { status: "checking" }
  | { status: "connected"; data: HealthResponse }
  | { status: "unavailable" };

function HealthBadge({ health }: { health: HealthState }) {
  if (health.status === "checking") {
    return <span className="status statusChecking">Checking API</span>;
  }

  if (health.status === "connected") {
    return <span className="status statusConnected">Backend connected</span>;
  }

  return <span className="status statusUnavailable">Backend unavailable</span>;
}

export default function App() {
  const [health, setHealth] = useState<HealthState>({ status: "checking" });

  useEffect(() => {
    let isMounted = true;

    getHealth()
      .then((data) => {
        if (isMounted) {
          setHealth({ status: "connected", data });
        }
      })
      .catch(() => {
        if (isMounted) {
          setHealth({ status: "unavailable" });
        }
      });

    return () => {
      isMounted = false;
    };
  }, []);

  return (
    <main className="appShell">
      <section className="intro" aria-labelledby="app-title">
        <p className="eyebrow">Foundation build</p>
        <h1 id="app-title">Pharma Intelligence</h1>
        <p className="summary">
          Pharmaceutical distribution platform foundation for Algeria, designed
          for future expansion across Africa.
        </p>
      </section>

      <section className="healthPanel" aria-label="Backend API health">
        <div>
          <p className="panelLabel">Backend API</p>
          <HealthBadge health={health} />
        </div>
        {health.status === "connected" ? (
          <p className="serviceName">{health.data.service}</p>
        ) : null}
      </section>
    </main>
  );
}
