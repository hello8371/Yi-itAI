export default {
  async fetch(request, env) {
    const corsHeaders = {
      "Access-Control-Allow-Origin": "*",
      "Access-Control-Allow-Methods": "POST, OPTIONS",
      "Access-Control-Allow-Headers": "Content-Type, Authorization"
    };

    if (request.method === "OPTIONS") {
      return new Response(null, { status: 204, headers: corsHeaders });
    }

    if (request.method !== "POST") {
      return new Response(JSON.stringify({ error: "Yalnızca POST isteği desteklenir." }), {
        status: 405,
        headers: { "Content-Type": "application/json", ...corsHeaders }
      });
    }

    try {
      const body = await request.json();
      const message = String(body.message || "").trim();
      const mode = String(body.mode || "Genel Sohbet");
      const modelLabel = String(body.model || "AIyiğitQM");
      const fileName = body.fileName ? String(body.fileName) : "";
      const fileContent = body.fileContent ? String(body.fileContent).slice(0, 4000) : "";
      const history = Array.isArray(body.history) ? body.history.slice(-8) : [];

      if (!message) {
        return new Response(JSON.stringify({ error: "Boş mesaj gönderilemez." }), {
          status: 400,
          headers: { "Content-Type": "application/json", ...corsHeaders }
        });
      }

      const apiKey = env.AI_API_KEY;
      if (!apiKey) {
        return new Response(
          JSON.stringify({ error: "Worker üzerinde AI_API_KEY tanımlanmamış." }),
          {
            status: 500,
            headers: { "Content-Type": "application/json", ...corsHeaders }
          }
        );
      }

      // Groq hariç OpenAI-uyumlu uç nokta (varsayılan OpenRouter)
      const endpoint = env.AI_ENDPOINT || "https://openrouter.ai/api/v1/chat/completions";
      if (/groq/i.test(endpoint)) {
        return new Response(
          JSON.stringify({ error: "Groq uç noktası devre dışı bırakıldı." }),
          {
            status: 400,
            headers: { "Content-Type": "application/json", ...corsHeaders }
          }
        );
      }

      const modelMap = {
        "AIyiğitQM": env.MODEL_QWEN || "qwen/qwen-2.5-72b-instruct:free",
        "YİĞİTssMODEL3": env.MODEL_LLAMA || "meta-llama/llama-3.3-70b-instruct:free"
      };
      const upstreamModel = modelMap[modelLabel] || modelMap["AIyiğitQM"];

      const userPrompt = fileContent
        ? `Dosya (${fileName || "ek"}):\n${fileContent}\n\nSoru: ${message}`
        : message;

      const messages = [
        {
          role: "system",
          content: `Sen YİĞİT AI asistanısın. Mod: ${mode}. Yanıtlarını Türkçe, net ve yardımcı ver.`
        },
        ...history
          .filter(m => m && typeof m.content === "string")
          .map(m => ({
            role: m.role === "assistant" ? "assistant" : "user",
            content: m.content
          })),
        { role: "user", content: userPrompt }
      ];

      const upstreamRes = await fetch(endpoint, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Authorization": `Bearer ${apiKey}`,
          "HTTP-Referer": "https://hello8371.github.io",
          "X-Title": "YIGIT AI Cloud"
        },
        body: JSON.stringify({
          model: upstreamModel,
          messages
        })
      });

      const upstreamData = await upstreamRes.json();
      if (!upstreamRes.ok) {
        const errMsg =
          upstreamData && upstreamData.error && upstreamData.error.message
            ? upstreamData.error.message
            : `Upstream HTTP ${upstreamRes.status}`;
        return new Response(JSON.stringify({ error: errMsg }), {
          status: upstreamRes.status,
          headers: { "Content-Type": "application/json", ...corsHeaders }
        });
      }

      const reply =
        upstreamData &&
        upstreamData.choices &&
        upstreamData.choices[0] &&
        upstreamData.choices[0].message &&
        upstreamData.choices[0].message.content
          ? upstreamData.choices[0].message.content.trim()
          : "";

      return new Response(
        JSON.stringify({
          reply: reply || "Model boş yanıt döndü.",
          model: modelLabel
        }),
        {
          status: 200,
          headers: { "Content-Type": "application/json", ...corsHeaders }
        }
      );
    } catch (err) {
      return new Response(
        JSON.stringify({ error: `Worker hatası: ${err.message}` }),
        {
          status: 500,
          headers: { "Content-Type": "application/json", ...corsHeaders }
        }
      );
    }
  }
};
