export const config = {
  routes: [
    {
      src: "^/api/(.*)$",
      dest: "$BACKEND_URL/api/$1",
      env: ["BACKEND_URL"],
    },
  ],
};
