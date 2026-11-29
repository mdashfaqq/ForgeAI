import { BrowserRouter, Routes, Route } from 'react-router-dom'
import Layout from './components/Layout'
import BuildAgent from './pages/BuildAgent'
import ChatAgent from './pages/ChatAgent'
import ViewArtifacts from './pages/ViewArtifacts'

function App() {
  return (
    <BrowserRouter>
      <Layout>
        <Routes>
          <Route path="/" element={<BuildAgent />} />
          <Route path="/chat" element={<ChatAgent />} />
          <Route path="/artifacts" element={<ViewArtifacts />} />
        </Routes>
      </Layout>
    </BrowserRouter>
  )
}

export default App
