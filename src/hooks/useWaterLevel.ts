import { useState, useEffect } from "react";

interface WaterLevelData {
        percentage: number | null;
        loading: boolean;
        error: string | null;
        lastUpdated: Date | null;
}

export const useWaterLevel = () => {
        const [data, setData] = useState<WaterLevelData>({
                  percentage: null,
                  loading: true,
                  error: null,
                  lastUpdated: null,
        });

        useEffect(() => {
                  const fetchWaterLevel = async () => {
                              // Primary source: data/water-level.json, updated by a GitHub Action from
                              // MITECO's official weekly database (embalses.net blocks servers).
                              try {
                                            const jsonUrl = `https://raw.githubusercontent.com/sendept/termasdebande/main/data/water-level.json?t=${Date.now()}`;
                                            const res = await fetch(jsonUrl, { cache: "no-store" });
                                            if (res.ok) {
                                                            const json = await res.json();
                                                            if (typeof json.percentage === "number") {
                                                                              setData({ percentage: json.percentage, loading: false, error: null, lastUpdated: new Date() });
                                                                              return;
                                                            }
                                            }
                              } catch {
                                            // fall through to the proxy
                              }

                              // Fallback: own PHP proxy on DreamHost.
                              try {
                                            const targetUrl = "https://www.embalses.net/pantano-706-las-conchas.html";

                                // Own server-side PHP proxy (no longer dependent on flaky third-party CORS proxies)
                                const proxyUrl = `/proxy.php?url=${encodeURIComponent(targetUrl)}`;

                                const response = await fetch(proxyUrl);

                                if (!response.ok) {
                                                throw new Error("Proxy error");
                                }

                                const html = await response.text();

                                if (!html.includes('embalses')) {
                                                throw new Error("Unexpected response");
                                }

                                // Strategy 1 (primary): og:description meta tag — this is the OFFICIAL,
                                // confirmed weekly percentage shown as the headline figure on embalses.net.
                                // Example: 'El embalse de Las Conchas acumula 68 hm3 (85.00%)...'
                                // Accepts "85.00%", "33,75 %" (format used since Dec 2026) and "34 %".
                                const ogMatch = html.match(/og:description[^>]+content="[^"]*?(\d{1,3})(?:[.,](\d{1,2}))?\s*%/);
                                            if (ogMatch) {
                                                            const percentage = parseFloat(`${ogMatch[1]}.${ogMatch[2] ?? '0'}`);
                                                            setData({ percentage, loading: false, error: null, lastUpdated: new Date() });
                                                            return;
                                            }

                                // Strategy 2 (fallback only): "Tiempo Real" table, today's row.
                                // NOTE: embalses.net explicitly marks this table's data as unconfirmed
                                // and not used in official totals, so it's only used if the og:description
                                // figure is unavailable for some reason.
                                const today = new Date();
                                            const day = String(today.getDate()).padStart(2, '0');
                                            const month = String(today.getMonth() + 1).padStart(2, '0');
                                            const year = today.getFullYear();
                                            const dateStr = `${day}-${month}-${year}`;

                                const dateIdx = html.indexOf(dateStr);
                                            if (dateIdx > -1) {
                                                            const snippet = html.substring(dateIdx, dateIdx + 300);
                                                            const pctMatch = snippet.match(/(\d{1,3})[,.](\d{1,2})\s*%/);
                                                            if (pctMatch) {
                                                                              const percentage = parseFloat(`${pctMatch[1]}.${pctMatch[2]}`);
                                                                              setData({ percentage, loading: false, error: null, lastUpdated: new Date() });
                                                                              return;
                                                            }
                                            }

                                setData({
                                                percentage: null,
                                                loading: false,
                                                error: "No se pudo leer el nivel",
                                                lastUpdated: null,
                                });

                              } catch (err) {
                                            setData({
                                                            percentage: null,
                                                            loading: false,
                                                            error: "Error de conexión",
                                                            lastUpdated: null,
                                            });
                              }
                  };

                      fetchWaterLevel();

                      // Refresh every 30 minutes
                      const interval = setInterval(fetchWaterLevel, 30 * 60 * 1000);
                  return () => clearInterval(interval);
        }, []);

        return data;
};
