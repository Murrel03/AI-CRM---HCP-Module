import axios from "axios";

const client = axios.create({
  baseURL: process.env.REACT_APP_API_URL || "http://localhost:8000",
});

export const postChatInteraction = (payload) =>
  client.post("/interactions/chat", payload);
export const patchInteraction = (interactionId, payload) =>
  client.patch(`/interactions/${interactionId}`, payload);
export const getRecentInteractions = () =>
  client.get("/interactions/recent");
