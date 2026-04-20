module.exports = {
  apps: [
    {
      name: "edusync-ui",
      script: "./dist/EdusyncUI/server.js",
      env: {
        NODE_ENV: "production",
        PORT: process.env.PORT || "3001",
      },
    }
  ]
};