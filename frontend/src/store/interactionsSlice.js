import { createSlice, createAsyncThunk } from "@reduxjs/toolkit";
import * as api from "../api/api";

export const fetchRecentInteractions = createAsyncThunk(
  "interactions/fetchRecent",
  async () => {
    const res = await api.getRecentInteractions();
    return res.data;
  }
);

// The rep's ONLY entry point. current_interaction_id tells the backend/agent
// which record (if any) is on screen right now, so a correction like "sorry,
// actually..." lands on the right row instead of creating a new one.
export const sendChatMessage = createAsyncThunk(
  "interactions/sendChatMessage",
  async (message, { dispatch, getState }) => {
    const state = getState();
    const currentInteractionId = state.interactions.draftInteraction?.id || null;
    const res = await api.postChatInteraction({
      message,
      current_interaction_id: currentInteractionId,
    });
    dispatch(fetchRecentInteractions());
    return res.data; // { reply, kind, interaction }
  }
);

// Fires only when the rep corrects a field the AI already populated directly
// in the form panel (blur-to-save), not as a manual first-entry path.
export const saveInteractionEdits = createAsyncThunk(
  "interactions/saveEdits",
  async ({ interactionId, updates }, { dispatch }) => {
    const res = await api.patchInteraction(interactionId, updates);
    dispatch(fetchRecentInteractions());
    return res.data;
  }
);

const initialState = {
  chatMessages: [],        // { role: "user"|"agent", kind, content }
  draftInteraction: null,  // the interaction currently shown/editable in the form panel
  recentInteractions: [],
  status: "idle",
  error: null,
};

const interactionsSlice = createSlice({
  name: "interactions",
  initialState,
  reducers: {
    pushUserChatMessage(state, action) {
      state.chatMessages.push({ role: "user", content: action.payload });
    },
    updateDraftField(state, action) {
      if (state.draftInteraction) {
        const { field, value } = action.payload;
        state.draftInteraction[field] = value;
      }
    },
  },
  extraReducers: (builder) => {
    builder
      .addCase(fetchRecentInteractions.fulfilled, (state, action) => {
        state.recentInteractions = action.payload;
      })
      .addCase(sendChatMessage.pending, (state) => {
        state.status = "loading";
      })
      .addCase(sendChatMessage.fulfilled, (state, action) => {
        state.status = "idle";
        state.chatMessages.push({
          role: "agent",
          kind: action.payload.kind || "info",
          content: action.payload.reply,
        });
        if (action.payload.interaction) {
          state.draftInteraction = action.payload.interaction;
        }
      })
      .addCase(sendChatMessage.rejected, (state, action) => {
        state.status = "idle";
        state.chatMessages.push({
          role: "agent",
          kind: "info",
          content: "Sorry, something went wrong logging that. " + action.error.message,
        });
      })
      .addCase(saveInteractionEdits.pending, (state) => {
        state.status = "saving";
      })
      .addCase(saveInteractionEdits.fulfilled, (state, action) => {
        state.status = "idle";
        state.draftInteraction = action.payload;
      });
  },
});

export const { pushUserChatMessage, updateDraftField } = interactionsSlice.actions;
export default interactionsSlice.reducer;
