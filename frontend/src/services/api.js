import axios from "axios";

const API_BASE_URL =
    import.meta.env.VITE_API_BASE_URL || "/api";

const API = axios.create({
    baseURL: API_BASE_URL,
    headers: {
        "Content-Type": "application/json"
    }
});

export const sendMessage = async (question, chat_id) => {
    const response = await API.post("/chat", {
        question,
        chat_id
    });

    return response.data;
};

export const getChats = async () => {
    const response = await API.get("/chats");
    return response.data.chats;
};

export const getChat = async (chat_id) => {
    const response = await API.get(`/chats/${chat_id}`);
    return response.data;
};

export const deleteChat = async (chat_id) => {
    const response = await API.delete(`/chats/${chat_id}`);
    return response.data;
};

export const uploadFile = async (file) => {
    const formData = new FormData();
    formData.append("file", file);

    const response = await API.post("/upload", formData, {
        headers: {
            "Content-Type": "multipart/form-data"
        }
    });

    return response.data;
};

export const getUploads = async () => {
    const response = await API.get("/uploads");
    return response.data.uploads;
};

export const getSchema = async () => {
    const response = await API.get("/schema");
    return response.data;
};

export const exportChatPDF = async (chat_id) => {
    const response = await API.get(
        `/chats/${chat_id}/export`,
        {
            responseType: "blob"
        }
    );

    return response.data;
};

export default API;
