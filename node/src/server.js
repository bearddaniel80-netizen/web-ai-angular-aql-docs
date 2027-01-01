import express from "express";
import cors from "cors";
import { post_fastapi, delete_fastapi } from "./utils/fastapi.js";
import { requireLogin, denyUsers } from "./middleware/requireUser.js";
import { forwardFastapi } from "./middleware/forewardFastapi.js";
import { upload, upload_to_fastapi } from "./utils/fastapi.js";

const app = express();

app.use(express.json());
app.use("/api", requireLogin);
app.use(cors());

/*
 * ==================================================
 * Dynamic Routes
 * ==================================================
 */
app.get(
  "/api/examples/:filename",
  forwardFastapi(
    (req) => `/api/examples/${encodeURIComponent(req.params.filename)}`
  )
);
app.get(
  "/api/scripts/:filename",
  forwardFastapi(
    (req) => `/api/scripts/${encodeURIComponent(req.params.filename)}`
  )
);
app.get(
  "/api/sources/:filename",
  forwardFastapi(
    (req) => `/api/sources/${encodeURIComponent(req.params.filename)}`
  )
);
app.get(
  "/api/:filename",
  forwardFastapi(
    (req) => `/api/${encodeURIComponent(req.params.filename)}`
  )
);
/*
 * ==================================================
 * Static Routes
 * ==================================================
 */
app.get("/api/data",
  forwardFastapi("/api/data")
);

app.get("/api/examples/list",
  forwardFastapi("/api/examples/list")
);

app.get("/api/scripts/list",
  forwardFastapi("/api/scripts/list")
);

app.get("/api/sources/list",
  forwardFastapi("/api/sources/list")
);

app.post("/api/uploads", denyUsers("guest", "prod"),  upload.single("file"),
  async (req, res) => {
    try {
      if (!req.file) {
        return res.status(400).json({
          error: "No file uploaded",
        });
      }

      const result = await upload_to_fastapi(
        "/api/uploads",
        req.file,
        {
          description: req.body.description,
        },
        { Authorization: req.headers.authorization }
      );

      res
        .status(result.status)
        .json(result.data);

    } catch (error) {
      console.error("Upload failed:", error);

      res.status(500).json({
        error: "Upload failed",
      });
    }
  }
);
if (process.env.RAG_ENABLED === "true") {
    app.use("/api/rag", denyUsers("guest"));
  app.get("/api/rag/status", forwardFastapi("/api/rag/status"));
  app.post("/api/rag/ask", async (req, res, next) => {
    try {
      const result = await post_fastapi("/api/rag/ask", { body: req.body });
      res.status(result.status).json(result.data);
    } catch (error) {
      next(error);
    }
  });
  app.get("/api/rag/history",
    forwardFastapi("/api/rag/history")
  );
  app.delete("/api/rag/history", async (req, res, next) => {
    try {
      const result = await delete_fastapi("/api/rag/history");
      if (result.ok) {
        return res.status(200).end(); // always end the response
      }
      res.status(result.status).json(result.data);
    } catch (error) {
      next(error);
    }
  });
}
app.listen(4000, "0.0.0.0", () => {
  console.log("Server listening on port 4000");
});